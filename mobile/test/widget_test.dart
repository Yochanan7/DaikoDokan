import 'package:daiko_scanner/analytics_page.dart';
import 'package:daiko_scanner/main.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('home exposes the companion modules and gates business actions', (
    tester,
  ) async {
    await tester.pumpWidget(const ScannerApp());
    for (final label in [
      'Scan & Sell',
      'Restock',
      'Add Product',
      'Invoice Scanner',
      'Stocktaking',
      'Receipts',
      'Analytics',
    ]) {
      expect(find.text(label), findsOneWidget);
    }
    await tester.tap(find.text('Restock'));
    await tester.pumpAndSettle();
    expect(find.text('Daiko Dokan server address'), findsOneWidget);
    expect(find.text('Password'), findsOneWidget);
  });

  test('Kathmandu reporting date crosses midnight at 18:15 UTC', () {
    expect(
      apiDate(kathmanduDate(DateTime.utc(2026, 12, 9, 18, 14))),
      '2026-12-09',
    );
    expect(
      apiDate(kathmanduDate(DateTime.utc(2026, 12, 9, 18, 15))),
      '2026-12-10',
    );
  });
}
