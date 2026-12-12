import 'dart:async';
import 'dart:io';

import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import 'business_api.dart';
import 'companion_ui.dart';
import 'invoice_camera.dart';
import 'invoice_ocr.dart';
import 'scanner_client.dart';

class InvoiceScannerPage extends StatefulWidget {
  const InvoiceScannerPage({super.key, required this.api, required this.shop});

  final BusinessApi api;
  final Json shop;

  @override
  State<InvoiceScannerPage> createState() => _InvoiceScannerPageState();
}

class _InvoiceScannerPageState extends State<InvoiceScannerPage> {
  final _picker = ImagePicker();
  XFile? _image;
  String _script = 'latin';
  String? _text;
  String? _captureId;
  String? _working;
  String? _error;
  String? _notice;
  bool _submitted = false;

  @override
  void initState() {
    super.initState();
    unawaited(_restoreGallerySelection());
  }

  Future<void> _restoreGallerySelection() async {
    try {
      final data = await _picker.retrieveLostData();
      if (!mounted || _image != null || _working != null) return;
      if (data.files?.firstOrNull case final image?) {
        _showImage(image);
      } else if (data.exception != null) {
        setState(
          () => _error =
              'The previous image could not be recovered. Import it again.',
        );
      }
    } catch (_) {
      // Recovery is optional. Capture and gallery import remain available.
    }
  }

  void _showImage(XFile image) {
    setState(() {
      _image = image;
      _captureId = newRequestId();
      _text = null;
      _error = null;
      _notice = null;
      _submitted = false;
    });
  }

  Future<void> _photograph() async {
    final photo = await Navigator.of(context)
        .push<XFile>(MaterialPageRoute(builder: (_) => const InvoiceCamera()));
    if (mounted && photo != null) _showImage(photo);
  }

  Future<void> _gallery() async {
    setState(() {
      _working = 'Opening gallery…';
      _error = null;
    });
    try {
      final file = await _picker.pickImage(
        source: ImageSource.gallery,
        maxWidth: 3000,
        maxHeight: 3000,
        requestFullMetadata: false,
      );
      if (mounted && file != null) _showImage(file);
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = 'Could not open the invoice image. Try another photo.',
        );
      }
    } finally {
      if (mounted) setState(() => _working = null);
    }
  }

  Future<void> _recognize() async {
    final image = _image;
    if (image == null || _working != null) return;
    setState(() {
      _working = 'Reading text on this phone…';
      _error = null;
      _notice = null;
      _text = null;
    });
    try {
      final text = await readInvoiceImage(image.path, _script);
      if (!mounted) return;
      if (text.trim().length < 4) {
        setState(
          () => _error = 'Very little text was read. Retake the invoice in brighter light.',
        );
      } else if (text.length > 24000) {
        setState(
          () => _error = 'This image contains too much text. Capture one invoice page at a time.',
        );
      } else {
        setState(() {
          _text = text;
          _notice = 'Text captured. Send it to the web app to review.';
        });
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = 'Could not read this image. Try a clearer photo or select the correct script.',
        );
      }
    } finally {
      if (mounted) setState(() => _working = null);
    }
  }

  Future<void> _send() async {
    if (_working != null || _submitted || _text == null || _captureId == null) {
      return;
    }
    setState(() {
      _working = 'Sending extracted text…';
      _error = null;
      _notice = null;
    });
    try {
      final invoice = await widget.api.post(
        'shops/${widget.shop['id']}/invoices/',
        {'capture_id': _captureId, 'text': _text, 'script': _script},
      );
      if (!mounted) return;
      setState(() {
        _submitted = true;
        _notice = invoice['duplicate'] == true
            ? 'Invoice #${invoice['id']} already exists. Open Invoice Scanner on the web.'
            : 'Invoice #${invoice['id']} is ready for review on the web.';
      });
    } on BusinessFailure catch (failure) {
      if (mounted) setState(() => _error = failure.message);
    } finally {
      if (mounted) setState(() => _working = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    final busy = _working != null;
    return ModuleScaffold(
      title: 'Invoice Scanner',
      loading: busy,
      error: _error,
      notice: _notice,
      children: [
        Text(widget.shop['name'] as String),
        const Text(
          'Photograph a printed supplier invoice. Only extracted text is sent for review.',
        ),
        FilledButton.icon(
          onPressed: busy ? null : _photograph,
          icon: const Icon(Icons.camera_alt_outlined),
          label: Text(_image == null ? 'Photograph invoice' : 'Retake photo'),
        ),
        OutlinedButton.icon(
          onPressed: busy ? null : _gallery,
          icon: const Icon(Icons.photo_library_outlined),
          label: const Text('Import from gallery'),
        ),
        if (_working case final progress?)
          Semantics(liveRegion: true, child: Text(progress)),
        if (_image case final image?) ...[
          ConstrainedBox(
            constraints: const BoxConstraints(maxHeight: 280),
            child: Image.file(
              File(image.path),
              fit: BoxFit.contain,
              semanticLabel: 'Invoice photo preview',
              errorBuilder: (_, _, _) => const Text(
                'Preview unavailable. Choose another invoice image.',
              ),
            ),
          ),
          InputDecorator(
            decoration: const InputDecoration(labelText: 'Printed script'),
            child: DropdownButton<String>(
              value: _script,
              isExpanded: true,
              underline: const SizedBox(),
              items: const [
                DropdownMenuItem(
                  value: 'latin',
                  child: Text('English / Latin'),
                ),
                DropdownMenuItem(
                  value: 'devanagari',
                  child: Text('Nepali / Devanagari (experimental)'),
                ),
              ],
              onChanged: busy || _submitted
                  ? null
                  : (value) => setState(() {
                      _script = value!;
                      _text = null;
                      _notice = null;
                      _error = null;
                    }),
            ),
          ),
          OutlinedButton(
            onPressed: busy || _submitted ? null : _recognize,
            child: const Text('Read invoice text'),
          ),
        ],
        if (_text case final text?) ...[
          ExpansionTile(
            title: const Text('Extracted text'),
            children: [SelectableText(text)],
          ),
          FilledButton(
            onPressed: busy || _submitted ? null : _send,
            child: const Text('Send for web review'),
          ),
        ],
      ],
    );
  }
}
