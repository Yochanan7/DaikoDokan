import 'dart:async';

import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import 'scan_queue.dart';
import 'scanner_client.dart';

class ScannerPage extends StatefulWidget {
  const ScannerPage({super.key});

  @override
  State<ScannerPage> createState() => _ScannerPageState();
}

class _ScannerPageState extends State<ScannerPage> with WidgetsBindingObserver {
  final _camera = MobileScannerController(
    facing: CameraFacing.back,
    detectionSpeed: DetectionSpeed.normal,
    detectionTimeoutMs: 250,
  );
  final _http = http.Client();
  late final _client = ScannerClient(_http);
  final _latch = ScanLatch();
  final _storage = const PhoneStorage();
  ScanQueue? _queue;
  String? _candidateValue;
  String? _candidateToken;
  Timer? _heartbeat;
  String? _preview;
  String? _error;
  bool _opening = true;
  bool _storageFailed = false;
  bool _connecting = false;
  bool _checking = false;
  bool _saving = false;
  bool _online = false;
  bool _disconnecting = false;
  bool _ended = false;
  bool _dialog = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    unawaited(_restore());
    _heartbeat = Timer.periodic(const Duration(seconds: 12), (_) {
      if (WidgetsBinding.instance.lifecycleState == AppLifecycleState.resumed) {
        unawaited(_sync());
      }
    });
  }

  Future<void> _restore() async {
    try {
      final saved = await ScanQueue.restore(_storage);
      if (!mounted) return;
      setState(() {
        _queue = saved;
        _storageFailed = false;
        _opening = false;
        _error = null;
        _preview = null;
        _latch.arm();
      });
      await _sync();
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _opening = false;
        _storageFailed = true;
        _error = 'Cannot read saved scans. Offline preview is available.';
        _latch.arm();
      });
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) unawaited(_sync());
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _heartbeat?.cancel();
    _http.close();
    unawaited(_camera.dispose());
    super.dispose();
  }

  bool get _busy =>
      _opening || _connecting || _disconnecting || _saving || _dialog;

  void _detect(BarcodeCapture capture) {
    if (!mounted ||
        _busy ||
        _ended ||
        capture.barcodes.length != 1 ||
        (_queue?.pending.length ?? 0) >= ScanQueue.capacity) {
      return;
    }
    final code = capture.barcodes.single;
    final raw = code.rawValue?.trim();
    if (raw == null) return;
    if (raw.contains('#scanner=')) {
      if (code.format == BarcodeFormat.qrCode &&
          _queue == null &&
          !_storageFailed &&
          raw != _candidateValue) {
        unawaited(_pair(raw));
      }
      return;
    }
    unawaited(_capture(raw));
  }

  Future<void> _capture(String raw) async {
    if (_busy || _ended || !_latch.armed || raw.contains('#scanner=')) return;
    final event = _latch.capture(raw);
    if (event == null) return;
    final queue = _queue;
    if (queue == null) {
      setState(() {
        _preview = event.barcode;
        if (!_storageFailed) _error = null;
      });
      unawaited(HapticFeedback.selectionClick());
      return;
    }
    setState(() {
      _saving = true;
      _preview = null;
    });
    try {
      await queue.add(event);
      if (!mounted) return;
      setState(() {
        _preview = event.barcode;
        if (!_ended) _error = null;
      });
      unawaited(HapticFeedback.selectionClick());
      unawaited(_sync());
    } catch (_) {
      if (!mounted) return;
      setState(
        () => _error =
            'Scan was not saved. Check device storage and scan it again.',
      );
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _pair(String raw) async {
    if (_queue != null || _busy || _storageFailed) return;
    raw = raw.trim();
    if (_candidateValue != raw) {
      _candidateValue = raw;
      _candidateToken = newDeviceToken();
    }
    final link = PairingLink.parse(raw);
    if (link == null) {
      setState(
        () => _error = 'Use the web pairing QR from a trusted HTTPS site. Local development requires ADB reverse.',
      );
      return;
    }
    setState(() {
      _connecting = true;
      _error = null;
    });
    try {
      final token = _candidateToken!;
      final shop = await _client.claim(link, token);
      if (!mounted) return;
      final queue = ScanQueue(_storage, link, token, shop);
      try {
        await queue.saveSession();
      } catch (_) {
        if (mounted) {
          setState(
            () => _error = 'Could not save the connection. Check device storage and retry pairing.',
          );
        }
        return;
      }
      if (!mounted) return;
      setState(() {
        _queue = queue;
        _candidateToken = _candidateValue = null;
        _online = true;
        _preview = null;
        _latch.arm();
      });
      unawaited(HapticFeedback.selectionClick());
    } catch (failure) {
      if (!mounted) return;
      setState(() {
        _error = failure is ScannerFailure && failure.sessionEnded
            ? 'Code expired or already used. Scan a new QR from the web.'
            : link.origin.scheme == 'http'
            ? 'Development server unreachable. Check ADB reverse and the web server.'
            : 'Unable to connect to ${link.origin.host}. Check your internet connection and the HTTPS address.';
      });
    } finally {
      if (mounted) setState(() => _connecting = false);
    }
  }

  Future<void> _enter({required bool pairing}) async {
    if (_busy) return;
    _dialog = true;
    var value = '';
    final label = pairing ? 'Pairing link' : 'Barcode';
    final result = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(pairing ? 'Use pairing link' : 'Enter barcode'),
        content: TextField(
          autofocus: true,
          keyboardType: pairing ? TextInputType.url : TextInputType.text,
          maxLength: pairing ? 2048 : 64,
          decoration: InputDecoration(labelText: label),
          autocorrect: false,
          enableSuggestions: false,
          onChanged: (text) => value = text,
          onSubmitted: (text) => Navigator.pop(context, text),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, value),
            child: Text(pairing ? 'Connect' : 'Use barcode'),
          ),
        ],
      ),
    );
    _dialog = false;
    if (!mounted || result == null) return;
    if (pairing) {
      await _pair(result);
    } else {
      if (result.trim().isEmpty ||
          result.contains('#scanner=') ||
          result.contains('\u0000') ||
          result.trim().runes.length > 64) {
        setState(
          () => _error = 'Enter a product barcode of up to 64 characters.',
        );
      } else {
        await _capture(result);
      }
    }
  }

  Future<void> _sync() async {
    final queue = _queue;
    if (queue == null || _checking || _disconnecting || _ended) return;
    setState(() => _checking = true);
    try {
      if (queue.pending.isEmpty) {
        await _client.heartbeat(queue.link, queue.token);
      }
      await queue.sync(_client, active: () => mounted && _queue == queue);
      if (!mounted) return;
      setState(() => _online = true);
    } catch (failure) {
      if (!mounted) return;
      setState(() {
        _online = false;
        if (failure is ScannerFailure &&
            (failure.sessionEnded || [400, 409].contains(failure.status))) {
          _ended = true;
          _latch.pause();
          _error = failure.sessionEnded
              ? 'Session ended. Check pending items against the web cart, then disconnect and pair again.'
              : 'The server rejected a scan. Review pending items before disconnecting.';
        }
      });
    } finally {
      if (mounted) setState(() => _checking = false);
    }
  }

  Future<void> _disconnect() async {
    final queue = _queue;
    if (queue == null || _busy || _checking) return;
    setState(() => _disconnecting = true);
    try {
      if (queue.pending.isNotEmpty) {
        final discard = await showDialog<bool>(
          context: context,
          builder: (context) => AlertDialog(
            title: const Text('Discard pending scans?'),
            content: Text(
              'Check these ${queue.pending.length} scans against the web cart first. They cannot be transferred to another pairing.',
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context, false),
                child: const Text('Keep scans'),
              ),
              TextButton(
                onPressed: () => Navigator.pop(context, true),
                child: const Text('Discard and disconnect'),
              ),
            ],
          ),
        );
        if (discard != true || !mounted) return;
      }
      String? warning;
      try {
        await _client.disconnect(queue.link, queue.token);
      } catch (_) {
        warning = 'Disconnected here. Close the scanner on the web too.';
      }
      await _storage.clear();
      if (!mounted) return;
      setState(() {
        _queue = null;
        _online = _ended = false;
        _preview = null;
        _error = warning;
        _latch.arm();
      });
    } catch (_) {
      if (mounted) {
        setState(
          () => _error =
              'Unable to clear the saved session. Retry disconnecting.',
        );
      }
    } finally {
      if (mounted) setState(() => _disconnecting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final queue = _queue;
    final pending = queue?.pending ?? [];
    final status = _opening
        ? 'Checking saved scans…'
        : _connecting
        ? 'Connecting…'
        : queue == null
        ? 'Unpaired · Offline preview'
        : _ended
        ? 'Session unavailable'
        : _checking
        ? 'Synchronizing…'
        : _online
        ? 'Connected'
        : 'Offline · Retrying automatically';
    return Scaffold(
      appBar: AppBar(
        title: const Text('Daiko Scanner'),
        actions: [
          IconButton(
            tooltip: 'Toggle torch',
            icon: const Icon(Icons.flashlight_on),
            onPressed: () async {
              try {
                await _camera.toggleTorch();
              } catch (_) {
                if (mounted) setState(() => _error = 'Torch unavailable.');
              }
            },
          ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: Stack(
                alignment: Alignment.center,
                fit: StackFit.expand,
                children: [
                  MobileScanner(
                    controller: _camera,
                    onDetect: _detect,
                    errorBuilder: (context, error) => Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Text(
                            'Camera unavailable. Check camera permission.',
                          ),
                          TextButton(
                            onPressed: () async {
                              try {
                                await _camera.start();
                              } catch (_) {
                                if (mounted) {
                                  setState(
                                    () => _error = 'Check camera permissions and try again.',
                                  );
                                }
                              }
                            },
                            child: const Text('Retry camera'),
                          ),
                        ],
                      ),
                    ),
                  ),
                  if (_latch.armed)
                    IgnorePointer(
                      child: Center(
                        child: Container(
                          width: 280,
                          height: 135,
                          decoration: BoxDecoration(
                            border: Border.all(
                              color: Colors.greenAccent,
                              width: 3,
                            ),
                            borderRadius: BorderRadius.circular(16),
                          ),
                        ),
                      ),
                    ),
                ],
              ),
            ),
            Flexible(
              child: SingleChildScrollView(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    children: [
                      if (queue != null)
                        Text(
                          queue.shop,
                          style: Theme.of(context).textTheme.titleLarge,
                        ),
                      Semantics(liveRegion: true, child: Text(status)),
                      if (_error != null)
                        Text(
                          _error!,
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            color: Theme.of(context).colorScheme.error,
                          ),
                        ),
                      if (_storageFailed)
                        TextButton(
                          onPressed: () {
                            setState(() => _opening = true);
                            unawaited(_restore());
                          },
                          child: const Text('Retry storage'),
                        ),
                      if (_preview != null) ...[
                        SelectableText(
                          _preview!,
                          style: Theme.of(context).textTheme.titleLarge,
                        ),
                        Text(
                          queue == null
                              ? 'Preview only. Nothing sent.'
                              : pending.isEmpty
                              ? 'Sent to server. Check the web cart.'
                              : 'Saved on this phone.',
                        ),
                      ],
                      if (pending.isNotEmpty)
                        ExpansionTile(
                          title: Text(
                            '${pending.length} pending · Check before checkout',
                          ),
                          children: [
                            for (final event in pending) Text(event.barcode),
                          ],
                        ),
                      if (pending.length >= ScanQueue.capacity)
                        const Text(
                          'Queue full. Reconnect before scanning more.',
                        ),
                      if (!_ended &&
                          !_opening &&
                          pending.length < ScanQueue.capacity) ...[
                        if (_latch.armed)
                          TextButton(
                            onPressed: _busy
                                ? null
                                : () => _enter(pairing: false),
                            child: const Text('Enter barcode'),
                          )
                        else
                          FilledButton.icon(
                            onPressed: _busy
                                ? null
                                : () => setState(() {
                                    _preview = null;
                                    _latch.arm();
                                  }),
                            icon: const Icon(Icons.qr_code_scanner),
                            label: const Text('Scan next item'),
                          ),
                      ],
                      if (queue == null && !_storageFailed && !_opening) ...[
                        const Text(
                          'Scan the QR in Record or Products to connect.',
                        ),
                        Wrap(
                          alignment: WrapAlignment.center,
                          children: [
                            OutlinedButton(
                              onPressed: _busy
                                  ? null
                                  : () => _enter(pairing: true),
                              child: const Text('Use pairing link'),
                            ),
                            if (_candidateValue != null)
                              TextButton(
                                onPressed: _busy
                                    ? null
                                    : () => _pair(_candidateValue!),
                                child: const Text('Retry pairing'),
                              ),
                          ],
                        ),
                      ],
                      if (queue != null)
                        Wrap(
                          alignment: WrapAlignment.center,
                          children: [
                            if (!_ended && (!_online || pending.isNotEmpty))
                              FilledButton(
                                onPressed: _checking || _busy ? null : _sync,
                                child: const Text('Reconnect'),
                              ),
                            TextButton(
                              onPressed: _busy || _checking
                                  ? null
                                  : _disconnect,
                              child: Text(
                                _disconnecting
                                    ? 'Disconnecting…'
                                    : 'Disconnect',
                              ),
                            ),
                          ],
                        ),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
