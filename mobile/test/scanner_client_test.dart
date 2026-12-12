import 'dart:convert';

import 'package:daiko_scanner/scanner_client.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

const id = 'd8ce8a88-45ad-476f-9f04-ac064d37fdce';
final claimToken = 'a' * 43;
final deviceToken = 'b' * 43;

String link(String origin) => '$origin/#scanner=$id.$claimToken';

void main() {
  test(
    'an HTML fallback or a missing event ID is never a scan acknowledgement',
    () async {
      for (final body in ['{}', '<html>Proxy</html>']) {
        final client = ScannerClient(
          MockClient((_) async => http.Response(body, 200)),
        );
        await expectLater(
          client.send(
            PairingLink.parse(link('https://shop.example'))!,
            deviceToken,
            ScanEvent('0001'),
          ),
          throwsA(isA<ScannerFailure>()),
        );
      }
    },
  );
  test(
    'local development QR uses Android IPv4 loopback and preserves the port',
    () {
      final pairing = PairingLink.parse(link('http://localhost:5173'))!;
      expect(pairing.origin.toString(), 'http://127.0.0.1:5173');
    },
  );

  test('pairing links only accept HTTPS or HTTP loopback; credentials stay out of URLs', () {
    final pairing = PairingLink.parse(link('https://shop.example'))!;
    expect(pairing.id, id);
    expect(pairing.claimToken, claimToken);
    expect(
      pairing.endpoint('claim').toString(),
      'https://shop.example/api/scanner/pairings/$id/claim/',
    );
    expect(PairingLink.parse(link('http://127.0.0.1:5173')), isNotNull);
    expect(PairingLink.parse(link('http://192.168.0.10:5173')), isNull);
    expect(PairingLink.parse(link('https://user@shop.example')), isNull);
    expect(
      PairingLink.parse('https://shop.example/#scanner=$id.invalid'),
      isNull,
    );
    expect(newDeviceToken(), matches(r'^[A-Za-z0-9_-]{43}$'));
  });

  test(
    'held frames do not repeat, and explicit rearming creates a new event ID',
    () {
      final latch = ScanLatch();
      expect(latch.capture('00123'), isNull);
      latch.arm();
      expect(latch.capture(' '), isNull);
      final first = latch.capture(' 00123 ')!;
      expect(first.barcode, '00123');
      expect(latch.capture('00123'), isNull);
      expect(latch.capture('00456'), isNull);
      latch.arm();
      final repeat = latch.capture('00123')!;
      expect(repeat.id, isNot(first.id));
      expect(repeat.barcode, first.barcode);
    },
  );

  test('a claim retry can prove possession of the device credential', () async {
    var requests = 0;
    final client = ScannerClient(
      MockClient((request) async {
        expect(request.url.path, endsWith('/claim/'));
        expect(request.followRedirects, isFalse);
        expect(jsonDecode(request.body), {'device_token': deviceToken});
        requests++;
        if (requests == 1) {
          expect(request.headers['authorization'], 'Bearer $claimToken');
          return http.Response('{}', 404);
        }
        expect(request.headers['authorization'], 'Bearer $deviceToken');
        return http.Response('{"shop_name":"Test checkout"}', 200);
      }),
    );
    expect(
      await client.claim(
        PairingLink.parse(link('https://shop.example'))!,
        deviceToken,
      ),
      'Test checkout',
    );
    expect(requests, 2);
  });

  test(
    'a scan retry sends the original ID and does not follow redirects',
    () async {
      final event = ScanEvent('00123');
      var postCount = 0;
      final client = ScannerClient(
        MockClient((request) async {
          expect(request.url.path, endsWith('/events/'));
          expect(request.followRedirects, isFalse);
          expect(request.headers['authorization'], 'Bearer $deviceToken');
          expect(jsonDecode(request.body), {
            'event_id': event.id,
            'barcode': '00123',
          });
          postCount++;
          return http.Response('{"id":"37"}', postCount == 1 ? 503 : 200);
        }),
      );
      final pairing = PairingLink.parse(link('https://shop.example'))!;
      await expectLater(
        client.send(pairing, deviceToken, event),
        throwsA(isA<ScannerFailure>()),
      );
      await client.send(pairing, deviceToken, event);
      expect(postCount, 2);
    },
  );
}
