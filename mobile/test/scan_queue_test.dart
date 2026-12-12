import 'dart:async';
import 'dart:convert';

import 'package:daiko_scanner/scan_queue.dart';
import 'package:daiko_scanner/scanner_client.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

class MemoryStorage implements ScanStorage {
  String? value;
  bool writable = true;
  @override
  Future<void> clear() async => value = null;
  @override
  Future<String?> load() async => value;
  @override
  Future<void> save(String data) async {
    if (!writable) throw StateError('write failed');
    value = data;
  }
}

void main() {
  late MemoryStorage storage;
  late ScanQueue queue;
  final link = PairingLink(
    Uri.parse('https://shop.example'),
    newRequestId(),
    newDeviceToken(),
  );
  bool active() => true;

  setUp(() {
    storage = MemoryStorage();
    queue = ScanQueue(storage, link, newDeviceToken(), 'Shop');
  });

  test(
    'lost acknowledgement, restart and reconnect preserve order and event IDs',
    () async {
      final first = ScanEvent('0007');
      final second = ScanEvent('0007');
      await queue.add(first);
      final attempts = <String>[];
      final server = <String>{};
      final client = ScannerClient(
        MockClient((request) async {
          expect(request.url, link.endpoint('events'));
          expect(request.headers['authorization'], 'Bearer ${queue.token}');
          final id = jsonDecode(request.body)['event_id'] as String;
          attempts.add(id);
          server.add(id);
          if (attempts.length == 1) throw http.ClientException('lost response');
          return http.Response('{"id":"7"}', 200);
        }),
      );
      await expectLater(
        queue.sync(client, active: active),
        throwsA(isA<http.ClientException>()),
      );
      await queue.add(second);
      expect(storage.value, isNot(contains(link.claimToken)));
      final restored = (await ScanQueue.restore(storage))!;
      await Future.wait([
        restored.sync(client, active: active),
        restored.sync(client, active: active),
      ]);
      expect(attempts, [first.id, first.id, second.id]);
      expect(server.length, 2);
      expect((await ScanQueue.restore(storage))!.pending, isEmpty);
    },
  );

  test('expiry and unreachable endpoints keep pending items with the original pairing', () async {
    final item = ScanEvent('001');
    await queue.add(item);
    final gone = ScannerClient(
      MockClient((_) async => http.Response('{}', 410)),
    );
    await expectLater(
      queue.sync(gone, active: active),
      throwsA(
        isA<ScannerFailure>().having((e) => e.sessionEnded, 'expired', true),
      ),
    );
    final unreachable = ScannerClient(
      MockClient((_) => Completer<http.Response>().future),
      timeout: const Duration(milliseconds: 20),
    );
    await expectLater(
      queue.sync(unreachable, active: active),
      throwsA(isA<TimeoutException>()),
    );
    final restored = (await ScanQueue.restore(storage))!;
    expect(restored.pending.single.id, item.id);
    expect(restored.link.id, link.id);
  });

  test(
    'a scan during delivery survives acknowledgement of the previous item',
    () async {
      await queue.add(ScanEvent('01'));
      final received = <String>[];
      final client = ScannerClient(
        MockClient((request) async {
          received.add(jsonDecode(request.body)['barcode']);
          if (received.length == 1) await queue.add(ScanEvent('02'));
          return http.Response('{"id":"1"}', 201);
        }),
      );
      await queue.sync(client, active: active);
      expect(received, ['01', '02']);
      expect(queue.pending, isEmpty);
    },
  );

  test('failed local save never marks an event as safely queued', () async {
    storage.writable = false;
    await expectLater(queue.add(ScanEvent('123')), throwsStateError);
    expect(queue.pending, isEmpty);
    storage.writable = true;
    await queue.add(ScanEvent('456'));
    expect(queue.pending.single.barcode, '456');
  });
}
