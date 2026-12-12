import 'dart:io';
import 'dart:ui' as ui;

import 'package:daiko_scanner/scan_queue.dart';
import 'package:daiko_scanner/scanner_client.dart';
import 'package:daiko_scanner/business_api.dart';
import 'package:http/http.dart' as http;
import 'package:daiko_scanner/main.dart' as app;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:integration_test/integration_test.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

Future<String?> decodeOffline() async {
  // EAN-13 4006381333931 with guard bars and quiet zones on both sides.
  const bars =
      '101'
      '0001101'
      '0100111'
      '0101111'
      '0111101'
      '0001001'
      '0110011'
      '01010'
      '1000010'
      '1000010'
      '1000010'
      '1110100'
      '1000010'
      '1100110'
      '101';
  final recorder = ui.PictureRecorder();
  final canvas = ui.Canvas(recorder);
  canvas.drawColor(const ui.Color(0xffffffff), ui.BlendMode.src);
  final ink = ui.Paint()..color = const ui.Color(0xff000000);
  for (var i = 0; i < bars.length; i++) {
    if (bars[i] == '1') {
      canvas.drawRect(ui.Rect.fromLTWH(60 + i * 5.0, 20, 5, 220), ink);
    }
  }
  final picture = recorder.endRecording();
  final image = await picture.toImage(595, 260);
  picture.dispose();
  final png = await image.toByteData(format: ui.ImageByteFormat.png);
  image.dispose();
  final scanner = MobileScannerController(autoStart: false);
  final directory = await Directory.systemTemp.createTemp('ean13-');
  try {
    final file = await File('${directory.path}/barcode.png')
        .writeAsBytes(png!.buffer.asUint8List());
    final capture = await scanner.analyzeImage(file.path);
    return capture?.barcodes.single.rawValue;
  } finally {
    await scanner.dispose();
    await directory.delete(recursive: true);
  }
}

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets(
    'cold start shows the offline home before sign-in or camera access',
    (tester) async {
      app.main();
      await tester.pumpAndSettle().timeout(const Duration(seconds: 10));
      expect(find.text('Scan & Sell'), findsOneWidget);
      await tester.tap(find.text('Sign in for business tools'));
      await tester.pumpAndSettle();
      expect(find.text('Daiko Dokan server address'), findsOneWidget);
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(find.text('Scan & Sell'), findsOneWidget);
    },
  );

  testWidgets('unpaired barcode preview works without a server', (
    tester,
  ) async {
    app.main();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Scan & Sell'));
    for (
      var attempt = 0;
      attempt < 50 && find.text('Enter barcode').evaluate().isEmpty;
      attempt++
    ) {
      await tester.pump(const Duration(milliseconds: 200));
    }
    expect(find.text('Unpaired · Offline preview'), findsOneWidget);
    await tester.tap(find.text('Enter barcode'));
    await tester.pump(const Duration(milliseconds: 500));
    await tester.enterText(find.byType(TextField), '00045');
    await tester.tap(find.text('Use barcode'));
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.text('Preview only. Nothing sent.'), findsOneWidget);
    expect(find.text('Scan next item'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
  });

  testWidgets('bundled Android decoder reads a retail barcode offline', (
    tester,
  ) async {
    expect(await tester.runAsync(decodeOffline), '4006381333931');
  });

  testWidgets('offline queue persists on Android without an available server', (
    tester,
  ) async {
    const storage = PhoneStorage();
    final link = PairingLink(
      Uri.parse('http://127.0.0.1:1'),
      newRequestId(),
      newDeviceToken(),
    );
    final queue = ScanQueue(storage, link, newDeviceToken(), 'QA');
    addTearDown(storage.clear);
    final scan = ScanEvent('00045');
    await queue.add(scan);
    final restored = (await ScanQueue.restore(storage))!;
    expect(restored.pending.single.id, scan.id);
    expect(restored.pending.single.barcode, '00045');
    final client = http.Client();
    addTearDown(client.close);
    await expectLater(
      BusinessApi(link.origin, client).signIn('qa', 'unused'),
      throwsA(isA<BusinessFailure>()),
    );
    await expectLater(
      restored.sync(ScannerClient(client), active: () => true),
      throwsException,
    );
    expect((await ScanQueue.restore(storage))!.pending.single.id, scan.id);
  });
}
