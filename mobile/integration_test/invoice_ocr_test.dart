import 'dart:io';
import 'dart:ui' as ui;

import 'package:daiko_scanner/invoice_ocr.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';

Future<String> extract(List<String> lines, String script) async {
  final recorder = ui.PictureRecorder();
  final canvas = ui.Canvas(recorder);
  canvas.drawColor(const ui.Color(0xffffffff), ui.BlendMode.src);
  for (final (index, text) in lines.indexed) {
    final paragraph =
        (ui.ParagraphBuilder(
                ui.ParagraphStyle(
                  fontSize: script == 'devanagari' ? 64 : 50,
                  fontFamily: 'sans-serif',
                ),
              )
              ..pushStyle(ui.TextStyle(color: const ui.Color(0xff000000)))
              ..addText(text))
            .build()
          ..layout(const ui.ParagraphConstraints(width: 1600));
    canvas.drawParagraph(paragraph, ui.Offset(40, 40 + index * 116.0));
  }
  final picture = recorder.endRecording();
  final image = await picture.toImage(1700, 850);
  picture.dispose();
  final png = await image.toByteData(format: ui.ImageByteFormat.png);
  image.dispose();
  final directory = await Directory.systemTemp.createTemp(
    'invoice-ocr-fixture-',
  );
  try {
    final file = await File('${directory.path}/invoice.png')
        .writeAsBytes(png!.buffer.asUint8List());
    return await readInvoiceImage(file.path, script);
  } finally {
    await directory.delete(recursive: true);
  }
}

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets(
    'Android Latin model reads a synthetic printed supplier invoice',
    (tester) async {
      final text = await tester.runAsync(
        () => extract([
          'Supplier: Mountain Dairy',
          'Invoice No: MD-2026/010',
          'Invoice Date: 10/12/2026',
          'Product         Qty         Cost         Amount',
          'Fresh Milk      3            40.25       120.75',
          'Total: 120.75',
        ], 'latin'),
      );
      expect(text, contains('Mountain Dairy'));
      expect(text, contains('Fresh Milk'));
      expect(text, contains('120.75'));
    },
  );

  testWidgets(
    'Android Devanagari model reads a separate printed Nepali fixture',
    (tester) async {
      final text = await tester.runAsync(
        () => extract([
          'आपूर्तिकर्ता: दुग्ध सहकारी',
          'बिल नं: १२३',
          'ताजा दूध      २      ५०.५०      १०१.००',
          'कुल जम्मा: १०१.००',
        ], 'devanagari'),
      );
      expect(text, contains('दूध'));
      expect(text, matches(RegExp(r'१०१|101')));
    },
  );
}
