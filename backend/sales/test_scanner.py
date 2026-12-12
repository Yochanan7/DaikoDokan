from datetime import timedelta
from secrets import token_urlsafe
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from .models import Product, Sale, ScannerEvent, ScannerPairing, Shop
from .scanner import ONLINE_WINDOW


class MobileScannerAPITest(APITestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model()
        cls.owner = users.objects.create_user(username="checkout")
        cls.other = users.objects.create_user(username="another_checkout")
        cls.owners = Group.objects.get_or_create(name="Shop Owner")[0]
        cls.owners.user_set.add(cls.owner, cls.other)
        cls.shop = Shop.objects.create(owner=cls.owner, name="Checkout", address="Itahari")
        cls.foreign_shop = Shop.objects.create(owner=cls.other, name="Other shop", address="Itahari")
        cls.product = Product.objects.create(shop=cls.shop, name="Rice", price="25.00", barcode="00123")
        Product.objects.create(shop=cls.foreign_shop, name="Foreign rice", price="99.00", barcode="00123")
        Product.objects.create(shop=cls.foreign_shop, name="Foreign soda", price="20.00", barcode="00222")

    def setUp(self):
        self.client.force_authenticate(self.owner)
        self.mobile = APIClient()
        self.device = token_urlsafe(32)

    def create(self):
        response = self.client.post(
            reverse("scanner-pairing-create"), {"shop": self.shop.pk}, format="json", secure=True,
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn("no-store", response["Cache-Control"])
        self.pairing_id = response.data["id"]
        self.claim_token = response.data["claim_token"]
        self.detail_url = reverse("scanner-pairing-detail", args=[self.pairing_id])
        return response.data

    def post(self, action, key, payload=None):
        return self.mobile.post(
            reverse(f"scanner-{action}", args=[self.pairing_id]),
            payload or {},
            format="json",
            secure=True,
            HTTP_AUTHORIZATION=f"Bearer {key}",
        )

    def claim(self):
        return self.post("claim", self.claim_token, {"device_token": self.device})

    def poll(self, after=None):
        return self.client.get(
            self.detail_url, {} if after is None else {"after": after}, secure=True,
        )

    def scan(self, barcode="00123", event_id=None):
        return self.post("event", self.device, {"barcode": barcode, "event_id": str(event_id or uuid4())})

    def test_pairing_rejects_other_users_and_insecure_remote_requests(self):
        url = reverse("scanner-pairing-create")
        response = self.client.post(url, {"shop": self.foreign_shop.pk}, format="json", secure=True)
        self.assertEqual(response.status_code, 404)
        response = self.client.post(url, {"shop": self.shop.pk}, format="json", REMOTE_ADDR="192.0.2.2")
        self.assertEqual(response.status_code, 403)
        self.create()
        self.client.force_authenticate(self.other)
        self.assertEqual(self.poll().status_code, 404)
        self.assertEqual(self.client.delete(self.detail_url, secure=True).status_code, 404)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.poll().status_code, 403)

    def test_browser_session_requires_csrf_for_creating_pairing(self):
        browser = APIClient(enforce_csrf_checks=True)
        browser.force_login(self.owner)
        response = browser.post(
            reverse("scanner-pairing-create"), {"shop": self.shop.pk}, format="json", secure=True,
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(ScannerPairing.objects.count(), 0)

    def test_single_claim_expiry_and_heartbeat(self):
        issued = self.create()
        self.assertEqual(self.poll().data["status"], "waiting")
        row = ScannerPairing.objects.get(pk=self.pairing_id)
        self.assertNotEqual(row.claim_digest, self.claim_token)
        self.assertEqual(self.scan().status_code, 404)
        self.assertEqual(self.post("claim", self.claim_token, {"device_token": self.claim_token}).status_code, 404)
        claim = self.claim()
        self.assertEqual(claim.status_code, 200, claim.data)
        self.assertGreater(claim.data["expires_at"], issued["expires_at"])
        self.assertEqual(claim.data["shop_name"], "Checkout")
        row.refresh_from_db()
        self.assertEqual(row.claim_digest, "")
        self.assertNotEqual(row.device_digest, self.device)
        self.assertEqual(self.post("claim", self.claim_token, {"device_token": token_urlsafe(32)}).status_code, 404)
        self.assertEqual(self.post("claim", self.device, {"device_token": self.device}).status_code, 200)
        self.assertEqual(self.poll().data["status"], "connected")
        ScannerPairing.objects.filter(pk=row.pk).update(last_seen_at=timezone.now() - ONLINE_WINDOW)
        self.assertEqual(self.poll().data["status"], "offline")
        self.assertEqual(self.post("heartbeat", self.device).status_code, 204)
        self.assertEqual(self.poll().data["status"], "connected")
        ScannerPairing.objects.filter(pk=row.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.poll().data["status"], "expired")
        self.assertEqual(self.scan().status_code, 410)
        self.create()
        ScannerPairing.objects.filter(pk=self.pairing_id).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.claim().status_code, 410)

    def test_event_retries_repeats_cursor_and_shop_lookup(self):
        self.create()
        self.assertEqual(self.claim().status_code, 200)
        event_id = uuid4()
        original = self.scan(" 00123 ", event_id)
        self.assertEqual(original.status_code, 201, original.data)
        retry = self.scan("00123", event_id)
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(original.data["id"], retry.data["id"])
        self.assertEqual(self.scan("00222", event_id).status_code, 409)
        repeat = self.scan()
        unknown = self.scan("00222")
        self.assertEqual(repeat.status_code, 201)
        self.assertEqual(unknown.status_code, 201)
        self.assertNotEqual(original.data["id"], repeat.data["id"])
        first = self.poll().data["events"]
        self.assertEqual(len(first), 3)
        self.assertEqual(first[0]["product"]["id"], self.product.pk)
        self.assertEqual(first[1]["product"]["id"], self.product.pk)
        self.assertIsNone(first[2]["product"])
        self.assertEqual(self.poll(repeat.data["id"]).data["events"], [first[2]])
        self.assertEqual(self.poll(unknown.data["id"]).data["events"], [])
        self.assertEqual(self.poll(-1).status_code, 400)
        self.assertEqual(ScannerEvent.objects.count(), 3)
        self.assertEqual(Sale.objects.count(), 0)

    def test_invalid_events_and_revocation(self):
        self.create()
        self.assertEqual(self.claim().status_code, 200)
        for barcode in (123, "", "x" * 65, "\x00"):
            self.assertEqual(self.scan(barcode).status_code, 400)
        self.assertEqual(self.scan(event_id="not-a-uuid").status_code, 400)
        self.assertEqual(ScannerEvent.objects.count(), 0)
        self.assertEqual(self.post("disconnect", self.device).status_code, 204)
        self.assertEqual(self.poll().data["status"], "closed")
        self.assertEqual(self.scan().status_code, 410)

    def test_pairings_for_the_same_shop_receive_independent_events(self):
        self.create()
        sales_url = self.detail_url
        sales_device = self.device
        self.assertEqual(self.claim().status_code, 200)
        event_id = uuid4()
        self.assertEqual(self.scan("00123", event_id).status_code, 201)

        self.create()
        self.device = token_urlsafe(32)
        self.assertEqual(self.claim().status_code, 200)
        self.assertEqual(self.poll().data["events"], [])
        self.assertEqual(self.post("heartbeat", sales_device).status_code, 404)
        self.assertEqual(self.scan("00222", event_id).status_code, 201)
        self.assertEqual([event["barcode"] for event in self.poll().data["events"]], ["00222"])
        sales = self.client.get(sales_url, secure=True)
        self.assertEqual([event["barcode"] for event in sales.data["events"]], ["00123"])

    def test_role_removal_revokes_mobile_access(self):
        self.create()
        self.assertEqual(self.claim().status_code, 200)
        self.owners.user_set.remove(self.owner)
        self.assertEqual(self.scan().status_code, 410)
        self.assertEqual(self.poll().status_code, 403)

    def test_web_disconnect_revokes_mobile_access_and_keeps_accepted_events(self):
        self.create()
        self.assertEqual(self.claim().status_code, 200)
        self.assertEqual(self.scan().status_code, 201)
        self.assertEqual(self.client.delete(self.detail_url, secure=True).status_code, 204)
        self.assertEqual(self.client.delete(self.detail_url, secure=True).status_code, 204)
        self.assertEqual(self.scan().status_code, 410)
        response = self.poll()
        self.assertEqual(response.data["status"], "closed")
        self.assertEqual(len(response.data["events"]), 1)

    def test_log_out_revokes_only_pairings_from_that_browser_session(self):
        self.client.force_authenticate(user=None)
        self.client.force_login(self.owner)
        self.create()
        self.assertEqual(self.claim().status_code, 200)
        other_browser = APIClient()
        other_browser.force_login(self.owner)
        other_browser.post(reverse("api_logout"), secure=True)
        self.assertEqual(self.scan().status_code, 201)
        self.client.post(reverse("api_logout"), secure=True)
        self.assertEqual(self.scan().status_code, 410)
