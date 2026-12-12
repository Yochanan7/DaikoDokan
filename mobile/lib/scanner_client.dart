import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:http/http.dart' as http;

import 'business_api.dart';

final _pairingPattern = RegExp(
  r'^scanner=([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.([A-Za-z0-9_-]{43})$',
);
final _random = Random.secure();

class PairingLink {
  const PairingLink(this.origin, this.id, this.claimToken);

  final Uri origin;
  final String id;
  final String claimToken;

  static PairingLink? parse(String value) {
    final uri = Uri.tryParse(value.trim());
    if (uri == null || !uri.hasFragment) return null;
    final match = _pairingPattern.firstMatch(uri.fragment);
    if (match == null) return null;
    final endpoint = BusinessApi.serverOrigin(uri.removeFragment().toString());
    if (endpoint == null) return null;
    return PairingLink(endpoint, match[1]!, match[2]!);
  }

  Uri endpoint(String action) =>
      origin.resolve('/api/scanner/pairings/$id/$action/');
}

String newDeviceToken() => base64Url
    .encode(List.generate(32, (_) => _random.nextInt(256)))
    .replaceAll('=', '');

String newRequestId() {
  final bytes = List.generate(16, (_) => _random.nextInt(256));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  final hex = bytes
      .map((byte) => byte.toRadixString(16).padLeft(2, '0'))
      .join();
  final id =
      '${hex.substring(0, 8)}-${hex.substring(8, 12)}-${hex.substring(12, 16)}-'
      '${hex.substring(16, 20)}-${hex.substring(20)}';
  return id;
}

class ScanEvent {
  const ScanEvent.restore(this.id, this.barcode);

  factory ScanEvent(String barcode) =>
      ScanEvent.restore(newRequestId(), barcode);

  final String id;
  final String barcode;
}

class ScanLatch {
  bool armed = false;

  void arm() => armed = true;
  void pause() => armed = false;

  ScanEvent? capture(String value) {
    final code = value.trim();
    if (!armed ||
        code.isEmpty ||
        code.runes.length > 64 ||
        code.contains('\u0000')) {
      return null;
    }
    pause();
    return ScanEvent(code);
  }
}

class ScannerFailure implements Exception {
  const ScannerFailure(this.status, this.message);

  final int status;
  final String message;
  bool get sessionEnded => status == 404 || status == 410;
}

class ScannerClient {
  ScannerClient(this._http, {this.timeout = const Duration(seconds: 8)});
  final Duration timeout;

  final http.Client _http;

  Future<String> claim(PairingLink link, String deviceToken) async {
    final data = {'device_token': deviceToken};
    http.Response response;
    try {
      response = await _post(link, 'claim', link.claimToken, data);
    } on ScannerFailure catch (failure) {
      if (failure.status != 404) rethrow;
      // The first claim may have succeeded even if its response never arrived.
      response = await _post(link, 'claim', deviceToken, data);
    }
    final result = _responseObject(response);
    if (result['shop_name'] is! String) throw _invalidResponse;
    return result['shop_name'] as String;
  }

  Future<void> heartbeat(PairingLink link, String deviceToken) async {
    final response = await _post(link, 'heartbeat', deviceToken);
    if (response.statusCode != 204) throw _invalidResponse;
  }

  Future<void> disconnect(PairingLink link, String deviceToken) async {
    final response = await _post(link, 'disconnect', deviceToken);
    if (response.statusCode != 204) throw _invalidResponse;
  }

  Future<void> send(
    PairingLink link,
    String deviceToken,
    ScanEvent event,
  ) async {
    final response = await _post(link, 'events', deviceToken, {
      'event_id': event.id,
      'barcode': event.barcode,
    });
    final id = _responseObject(response)['id'];
    if (id is! String || !RegExp(r'^[1-9][0-9]*$').hasMatch(id)) {
      throw _invalidResponse;
    }
  }

  static const _invalidResponse = ScannerFailure(
    502,
    'Invalid response from the scan server. Check the server address.',
  );

  Map<String, dynamic> _responseObject(http.Response response) {
    try {
      final data = jsonDecode(utf8.decode(response.bodyBytes));
      if (data is Map<String, dynamic>) return data;
    } on FormatException {
      // A proxy may return HTML with a successful status.
    }
    throw _invalidResponse;
  }

  Future<http.Response> _post(
    PairingLink link,
    String action,
    String token, [
    Map<String, String>? payload,
  ]) async {
    final response = await (() async {
      final request = http.Request('POST', link.endpoint(action))
        ..followRedirects = false
        ..headers.addAll({
          'Accept': 'application/json',
          'Authorization': 'Bearer $token',
        });
      if (payload != null) {
        request.headers['Content-Type'] = 'application/json';
        request.body = jsonEncode(payload);
      }
      return http.Response.fromStream(await _http.send(request));
    })().timeout(timeout);
    if (response.statusCode >= 200 && response.statusCode < 300) {
      return response;
    }

    var message = 'The server could not complete the request.';
    try {
      final body = jsonDecode(response.body);
      if (body is Map && body['detail'] is String) {
        message = body['detail'] as String;
      }
    } on FormatException {
      // A proxy error may return an HTML response.
    }
    throw ScannerFailure(response.statusCode, message);
  }
}
