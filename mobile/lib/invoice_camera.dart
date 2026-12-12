import 'dart:async';

import 'package:camera/camera.dart';
import 'package:material_ui/material_ui.dart';

class InvoiceCamera extends StatefulWidget {
  const InvoiceCamera({super.key});

  @override
  State<InvoiceCamera> createState() => _InvoiceCameraState();
}

class _InvoiceCameraState extends State<InvoiceCamera>
    with WidgetsBindingObserver {
  CameraController? _controller;
  Future<void> _cameraWork = Future.value();
  int _generation = 0;
  bool _capturing = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _openCamera();
  }

  void _openCamera() {
    final generation = ++_generation;
    _cameraWork = _cameraWork.then((_) async {
      if (!mounted || generation != _generation || _controller != null) return;
      CameraController? candidate;
      try {
        final available = await availableCameras();
        if (!mounted || generation != _generation) return;
        final rear = available
            .where((camera) => camera.lensDirection == CameraLensDirection.back)
            .firstOrNull;
        if (rear == null) {
          setState(
            () => _error =
                'No rear camera is available. Import an invoice image instead.',
          );
          return;
        }
        candidate = CameraController(
          rear,
          ResolutionPreset.high,
          enableAudio: false,
        );
        await candidate.initialize();
        if (!mounted || generation != _generation) {
          await candidate.dispose();
          return;
        }
        setState(() {
          _controller = candidate;
          _error = null;
        });
      } on CameraException {
        await candidate?.dispose();
        if (mounted && generation == _generation) {
          setState(
            () => _error = 'Could not start the rear camera. Check camera permissions or import an image.',
          );
        }
      }
    });
  }

  void _closeCamera() {
    _generation++;
    final controller = _controller;
    _controller = null;
    if (controller != null) {
      _cameraWork = _cameraWork.then((_) => controller.dispose());
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused) {
      setState(_closeCamera);
    } else if (state == AppLifecycleState.resumed) {
      _openCamera();
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _closeCamera();
    unawaited(_cameraWork);
    super.dispose();
  }

  Future<void> _capture() async {
    final controller = _controller;
    if (controller == null || _capturing) return;
    setState(() {
      _capturing = true;
      _error = null;
    });
    try {
      final image = await controller.takePicture();
      if (mounted) Navigator.of(context).pop(image);
    } on CameraException {
      if (mounted) {
        setState(() => _error = 'Could not capture the invoice. Try again.');
      }
    } finally {
      if (mounted) setState(() => _capturing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final controller = _controller;
    return Scaffold(
      appBar: AppBar(title: const Text('Photograph invoice')),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: Center(
                child: controller != null
                    ? CameraPreview(controller)
                    : _error != null
                    ? Padding(
                        padding: const EdgeInsets.all(20),
                        child: Text(_error!),
                      )
                    : const CircularProgressIndicator(),
              ),
            ),
            if (controller != null && _error != null) Text(_error!),
            const Padding(
              padding: EdgeInsets.all(12),
              child: Text('Keep the whole page in frame and avoid glare.'),
            ),
            Padding(
              padding: const EdgeInsets.only(bottom: 16),
              child: FilledButton.icon(
                onPressed: controller == null || _capturing ? null : _capture,
                icon: const Icon(Icons.camera_alt_outlined),
                label: const Text('Capture invoice'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
