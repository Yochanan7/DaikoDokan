import 'dart:convert';

import 'package:flutter/services.dart';

import 'business_api.dart';
import 'scanner_client.dart';

abstract interface class ScanStorage {
  Future<String?> load();
  Future<void> save(String value);
  Future<void> clear();
}

class PhoneStorage implements ScanStorage {
  const PhoneStorage();
  static const channel = MethodChannel('daiko/scans');
  static const limit = Duration(seconds: 5);

  @override
  Future<String?> load() => channel.invokeMethod<String>('load').timeout(limit);
  @override
  Future<void> save(String value) =>
      channel.invokeMethod<void>('save', value).timeout(limit);
  @override
  Future<void> clear() => channel.invokeMethod<void>('clear').timeout(limit);
}

/// Only a claimed session can own an outbox. Never move events between pairings.
class ScanQueue {
  ScanQueue(this.storage, this.link, this.token, this.shop);

  final ScanStorage storage;
  final PairingLink link;
  final String token;
  final String shop;
  static const capacity = 100;
  List<ScanEvent> _events = [];
  List<ScanEvent> get pending => List.unmodifiable(_events);
  Future<void> _writes = Future.value();
  bool _sending = false;

  static Future<ScanQueue?> restore(ScanStorage storage) async {
    final raw = await storage.load();
    if (raw == null) return null;
    final data = jsonDecode(raw) as Map<String, dynamic>;
    final origin = BusinessApi.serverOrigin(data['origin']);
    final token = data['device'] as String;
    final id = data['pairing'] as String;
    if (origin == null ||
        PairingLink.parse('$origin/#scanner=$id.$token') == null) {
      throw const FormatException('Invalid stored session');
    }
    final queue = ScanQueue(
      storage,
      PairingLink(origin, id, ''),
      token,
      data['shop'],
    );
    queue._events = (data['events'] as List)
        .map((event) => ScanEvent.restore(event['id'], event['barcode']))
        .toList();
    return queue;
  }

  // A response can arrive while a second item is being saved. Serialize the
  // two disk edits, leaving the camera usable while the network is down.
  Future<void> _edit(List<ScanEvent> Function(List<ScanEvent>) update) {
    final next = _writes.then((_) async {
      final events = update(_events);
      await storage.save(
        jsonEncode({
          'origin': link.origin.origin,
          'pairing': link.id,
          'device': token,
          'shop': shop,
          'events': [
            for (final event in events)
              {'id': event.id, 'barcode': event.barcode},
          ],
        }),
      );
      _events = events;
    });
    _writes = next.catchError((Object _) {});
    return next;
  }

  Future<void> saveSession() => _edit((events) => events);

  Future<void> add(ScanEvent event) => _edit((events) {
    if (events.length >= capacity) throw StateError('Queue full');
    return [...events, event];
  });

  Future<void> sync(
    ScannerClient client, {
    required bool Function() active,
  }) async {
    if (_sending) return;
    _sending = true;
    try {
      while (_events.isNotEmpty && active()) {
        final event = _events.first;
        await client.send(link, token, event);
        // If the page closed or the write fails, the same UUID is safe to retry.
        if (!active()) return;
        await _edit((events) => events.sublist(1));
      }
    } finally {
      _sending = false;
    }
  }
}
