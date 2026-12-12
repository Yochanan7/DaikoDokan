import 'package:daiko_scanner/business_api.dart';
import 'package:daiko_scanner/restock_page.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  testWidgets(
    'editing a looked-up barcode invalidates the previous stock action',
    (tester) async {
      final api = BusinessApi(
        Uri.parse('https://shop.example'),
        MockClient((request) async {
          expect(request.method, 'GET');
          return http.Response('{"id":1,"name":"Tea","stock_quantity":3}', 200);
        }),
      );
      addTearDown(api.close);
      await tester.pumpWidget(
        MaterialApp(
          home: RestockPage(api: api, shop: const {'id': 7, 'name': 'Shop'}),
        ),
      );
      await tester.enterText(find.byType(TextField).first, '001');
      await tester.tap(find.text('Find product'));
      await tester.pumpAndSettle();
      expect(find.text('Confirm restock'), findsOneWidget);
      await tester.enterText(find.byType(TextField).first, '002');
      await tester.pumpAndSettle();
      expect(find.text('Confirm restock'), findsNothing);
    },
  );
}
