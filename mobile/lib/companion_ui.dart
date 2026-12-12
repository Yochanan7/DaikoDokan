import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import 'scanner_client.dart';

const successColor = Color(0xff17663d);

class ModuleScaffold extends StatelessWidget {
  const ModuleScaffold({
    super.key,
    required this.title,
    required this.children,
    this.loading = false,
    this.error,
    this.notice,
  });

  final String title;
  final List<Widget> children;
  final bool loading;
  final String? error;
  final String? notice;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(title)),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          if (loading)
            Semantics(label: 'Loading', child: LinearProgressIndicator()),
          if (error != null)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: Semantics(
                liveRegion: true,
                child: Text(
                  error!,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ),
            ),
          if (notice != null)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: Semantics(
                liveRegion: true,
                child: Text(
                  notice!,
                  style: const TextStyle(color: successColor),
                ),
              ),
            ),
          ...children.map(
            (child) => Padding(
              padding: const EdgeInsets.only(bottom: 14),
              child: child,
            ),
          ),
        ],
      ),
    ),
  );
}

Future<String?> scanBarcode(BuildContext context) =>
    Navigator.of(context)
        .push<String>(MaterialPageRoute(builder: (_) => const _BarcodePage()));

class _BarcodePage extends StatefulWidget {
  const _BarcodePage();
  @override
  State<_BarcodePage> createState() => _BarcodePageState();
}

class _BarcodePageState extends State<_BarcodePage> {
  final camera = MobileScannerController(facing: CameraFacing.back);
  final latch = ScanLatch()..arm();

  @override
  void dispose() {
    unawaited(camera.dispose());
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('Scan product barcode'),
      actions: [
        IconButton(
          onPressed: camera.toggleTorch,
          tooltip: 'Toggle torch',
          icon: const Icon(Icons.flashlight_on),
        ),
      ],
    ),
    body: MobileScanner(
      controller: camera,
      onDetect: (capture) {
        if (!mounted || capture.barcodes.length != 1) return;
        final value = capture.barcodes.single.rawValue;
        if (value == null || PairingLink.parse(value) != null) return;
        final event = latch.capture(value);
        if (event != null) Navigator.of(context).pop(event.barcode);
      },
      errorBuilder: (context, error) => const Center(
        child: Text(
          'Camera unavailable. Check camera permission or enter a barcode instead.',
        ),
      ),
    ),
  );
}
