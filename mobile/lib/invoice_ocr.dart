import 'dart:math' as math;

import 'package:google_mlkit_text_recognition/google_mlkit_text_recognition.dart';

typedef InvoiceFragment = ({
  String text,
  double left,
  double center,
  double height,
});

/// OCR can return each table column as a different block. Rejoin fragments
/// that share a baseline before handing the text to the invoice parser.
String invoiceReadingOrder(Iterable<InvoiceFragment> fragments) {
  // The Android recognizer sometimes inserts a virama after a dependent
  // vowel sign. Keep actual consonant conjuncts and all quantities intact.
  final strayVirama = RegExp(r'(?<=[\u093e-\u094c])\u094d');
  final ordered =
      fragments.where((fragment) => fragment.text.trim().isNotEmpty).toList()
        ..sort((first, second) => first.center.compareTo(second.center));
  final rows = <List<InvoiceFragment>>[];
  for (final fragment in ordered) {
    final previous = rows.lastOrNull?.first;
    if (previous != null &&
        (previous.center - fragment.center).abs() <=
            math.min(previous.height, fragment.height) * .45) {
      rows.last.add(fragment);
    } else {
      rows.add([fragment]);
    }
  }

  return rows
      .map((row) {
        row.sort((first, second) => first.left.compareTo(second.left));
        return row
            .map((part) => part.text.trim().replaceAll(strayVirama, ''))
            .join('  ');
      })
      .join('\n');
}

Future<String> readInvoiceImage(String path, String script) async {
  final reader = TextRecognizer(
    script: script == 'devanagari'
        ? TextRecognitionScript.devanagiri
        : TextRecognitionScript.latin,
  );
  try {
    final result = await reader.processImage(InputImage.fromFilePath(path));
    final fragments = result.blocks
        .expand((block) => block.lines)
        .map(
          (line) => (
            text: line.text,
            left: line.boundingBox.left,
            center: line.boundingBox.center.dy,
            height: line.boundingBox.height,
          ),
        );
    return invoiceReadingOrder(fragments);
  } finally {
    await reader.close();
  }
}
