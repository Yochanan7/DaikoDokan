import 'package:daiko_scanner/business_api.dart';
import 'package:daiko_scanner/scanner_client.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:integration_test/integration_test.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  // Opt in only with a disposable Django test database behind ADB reverse.
  const runCheckout = bool.fromEnvironment('DAIKO_DISPOSABLE_DB');
  testWidgets('real session, registration, pairing, retry, receipt and stock', (
    tester,
  ) async {
    final origin = Uri.parse('http://127.0.0.1:15173');
    final api = BusinessApi(origin, http.Client());
    final phone = http.Client();
    final scanner = ScannerClient(phone);
    addTearDown(api.close);
    addTearDown(phone.close);
    final username = 'qa_${newRequestId()}';
    final password = newDeviceToken();
    await api.object('auth/csrf/');
    await api.post('auth/register/', {
      'username': username,
      'email': '$username@example.test',
      'password1': password,
      'password2': password,
    });
    expect(await api.signIn(username, password), isEmpty);
    final shop = await api.post('shops/', {'name': 'दोकान', 'address': 'Test'});
    final shopId = shop['id'] as int;
    final product = await api.post('products/', {
      'shop': shopId,
      'name': 'Tea',
      'price': '22.50',
      'barcode': '0007',
      'opening_quantity': 3,
    });
    expect((await api.lookup(shopId, '0007'))['id'], product['id']);
    final pairing = await api.post('scanner/pairings/', {'shop': shopId});
    final link = PairingLink(origin, pairing['id'], pairing['claim_token']);
    final device = newDeviceToken();
    expect(await scanner.claim(link, device), shop['name']);
    final event = ScanEvent('0007');
    await scanner.send(link, device, event);
    await scanner.send(link, device, event);
    final poll = await api.object('scanner/pairings/${link.id}/');
    expect((poll['events'] as List).single['product']['id'], product['id']);
    final basket = {
      'shop': shopId,
      'checkout_id': newRequestId(),
      'items': [
        {
          'product': product['id'],
          'quantity': 2,
          'expected_unit_price': '22.50',
        },
      ],
    };
    final sale = await api.post('sales/', basket);
    expect(await api.post('sales/', basket), sale);
    expect((await api.stock(product['id']))['stock_quantity'], 1);
    expect((await api.object('receipts/${sale['id']}/'))['total'], '45.00');
    await api.signOut();
    await expectLater(
      scanner.heartbeat(link, device),
      throwsA(
        isA<ScannerFailure>().having(
          (failure) => failure.status,
          'status',
          410,
        ),
      ),
    );
  }, skip: !runCheckout);
}
