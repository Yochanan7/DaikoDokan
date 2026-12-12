import 'package:daiko_scanner/invoice_ocr.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('stray virama after a vowel is removed without breaking conjuncts', () {
    expect(
      invoiceReadingOrder([
        (text: 'दू्ध दुग्ध १२३', left: 4, center: 20, height: 15),
      ]),
      'दूध दुग्ध १२३',
    );
  });
  test('invoice columns from different OCR blocks rejoin in reading order', () {
    final text = invoiceReadingOrder([
      (text: '120.75', left: 310, center: 102, height: 16),
      (text: '3', left: 180, center: 100, height: 16),
      (text: 'Fresh Milk', left: 20, center: 99, height: 17),
      (text: '40.25', left: 246, center: 101, height: 16),
      (text: 'Total: 120.75', left: 210, center: 127, height: 17),
    ]);
    expect(text, 'Fresh Milk  3  40.25  120.75\nTotal: 120.75');
  });

  test('separate Devanagari rows preserve script and digits', () {
    expect(
      invoiceReadingOrder([
        (text: 'दूध', left: 4, center: 20, height: 15),
        (text: '२', left: 65, center: 22, height: 14),
        (text: '१०१.००', left: 90, center: 21, height: 15),
        (text: 'कुल १०१.००', left: 4, center: 45, height: 15),
      ]),
      'दूध  २  १०१.००\nकुल १०१.००',
    );
  });
}
