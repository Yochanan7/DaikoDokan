import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

typedef Json = Map<String, dynamic>;

class BusinessFailure implements Exception {
  const BusinessFailure(this.message, {this.status});
  final String message;
  final int? status;
  bool get offline => status == null;
  @override
  String toString() => message;
}

class BusinessApi {
  BusinessApi(this.origin, this._client);

  final Uri origin;
  final http.Client _client;
  final _cookies = <String, String>{};
  String? _csrf;

  static Uri? serverOrigin(String value) {
    final uri = Uri.tryParse(value.trim());
    if (uri == null ||
        uri.host.isEmpty ||
        uri.host.contains('%') ||
        uri.port < 1 ||
        uri.port > 65535 ||
        uri.userInfo.isNotEmpty ||
        uri.hasQuery ||
        uri.hasFragment ||
        (uri.path != '' && uri.path != '/')) {
      return null;
    }
    if (uri.scheme == 'https') return Uri.parse(uri.origin);
    if (uri.scheme == 'http' &&
        (uri.host == 'localhost' || uri.host == '127.0.0.1')) {
      return Uri.parse(uri.origin).replace(host: '127.0.0.1');
    }
    return null;
  }

  Future<List<Json>> signIn(String username, String password) async {
    await object('auth/csrf/');
    if (_csrf == null || !_cookies.containsKey('csrftoken')) {
      throw const BusinessFailure(
        'Check the Daiko Dokan server address. No CSRF cookie was returned.',
        status: 502,
      );
    }
    await post('auth/login/', {'username': username, 'password': password});
    final me = await object('auth/me/');
    if (me['canAccessBusiness'] != true) {
      await signOut();
      throw const BusinessFailure(
        'This account has no business access.',
        status: 403,
      );
    }
    final shops = await list('shops/');
    if (shops.any((shop) => shop['id'] is! int || shop['name'] is! String)) {
      throw _invalidResponse;
    }
    return shops;
  }

  Future<void> signOut() async {
    try {
      await post('auth/logout/', {});
    } finally {
      _cookies.clear();
      _csrf = null;
    }
  }

  void close() => _client.close();

  Future<dynamic> get(String path, [Map<String, String>? query]) =>
      _request('GET', path, query: query);

  static const _invalidResponse = BusinessFailure(
    'Unexpected server response. Check the Daiko Dokan server address.',
    status: 502,
  );

  Future<Json> object(String path, [Map<String, String>? query]) async {
    final result = await get(path, query);
    if (result is! Json) throw _invalidResponse;
    return result;
  }

  Future<List<Json>> list(String path, [Map<String, String>? query]) async {
    final result = await get(path, query);
    if (result is! List || result.any((item) => item is! Json)) {
      throw _invalidResponse;
    }
    return result.cast<Json>();
  }

  Future<Json> post(String path, Json data) async {
    final result = await _request('POST', path, data: data);
    if (result is! Json) throw _invalidResponse;
    return result;
  }

  Future<Json> lookup(int shop, String barcode) =>
      object('products/barcode/', {'shop': '$shop', 'barcode': barcode});

  Future<Json> stock(int product) => object('inventory/$product/');

  Future<Json> restock(int product, int amount, String id) => post(
    'inventory/$product/restock/',
    {'quantity': amount, 'operation_id': id},
  );

  Future<dynamic> _request(
    String method,
    String path, {
    Map<String, String>? query,
    Json? data,
  }) async {
    final uri = origin.resolve('/api/$path').replace(queryParameters: query);
    final request = http.Request(method, uri)..followRedirects = false;
    request.headers['Accept'] = 'application/json';
    if (_cookies.isNotEmpty) {
      request.headers['Cookie'] = _cookies.entries
          .map((entry) => '${entry.key}=${entry.value}')
          .join('; ');
    }
    if (data != null) {
      request.headers['Content-Type'] = 'application/json';
      request.headers['Origin'] = origin.origin;
      if (_csrf != null) request.headers['X-CSRFToken'] = _csrf!;
      request.body = jsonEncode(data);
    }

    final http.Response response;
    try {
      response = await (() async {
        return http.Response.fromStream(await _client.send(request));
      })().timeout(const Duration(seconds: 12));
    } on TimeoutException {
      throw const BusinessFailure(
        'Connection timed out. Check your connection and retry.',
      );
    } on HandshakeException {
      throw const BusinessFailure(
        'Unable to verify the server certificate. Check the HTTPS address.',
      );
    } on IOException {
      throw const BusinessFailure(
        'Connection interrupted. Check the server address and retry.',
      );
    } on http.ClientException {
      throw const BusinessFailure('Offline or unable to reach Daiko Dokan.');
    }

    final cookies = response.headers['set-cookie'] ?? '';
    for (final match in RegExp(
      r'(?:^|,\s*)(sessionid|csrftoken)=([^;,]*)',
    ).allMatches(cookies)) {
      if (match[2]!.isEmpty) {
        _cookies.remove(match[1]);
      } else {
        _cookies[match[1]!] = match[2]!;
      }
    }
    dynamic result;
    try {
      result = jsonDecode(utf8.decode(response.bodyBytes));
    } on FormatException {
      if (response.statusCode < 300) {
        throw const BusinessFailure(
          'The server returned an invalid response.',
          status: 502,
        );
      }
    }
    final status = response.statusCode;
    if (status < 200 || status >= 300) {
      if (status == 401 && !path.startsWith('auth/') ||
          status == 403 &&
              result is Map &&
              result['detail'] ==
                  'Authentication credentials were not provided.') {
        throw const BusinessFailure(
          'Session expired. Return home, sign out and sign in again.',
          status: 401,
        );
      }
      final message = status >= 500
          ? 'Daiko Dokan is temporarily unavailable. You can retry.'
          : _errorText(result) ?? 'Request failed (HTTP $status).';
      throw BusinessFailure(message, status: status);
    }
    if (result is Map && result['csrfToken'] is String) {
      _csrf = result['csrfToken'] as String;
    }
    return result;
  }

  String? _errorText(dynamic data) {
    if (data is String) return data;
    if (data is List && data.isNotEmpty) return _errorText(data.first);
    if (data is Map && data.isNotEmpty) {
      return _errorText(
        data['detail'] ?? data['error'] ?? data['message'] ?? data.values.first,
      );
    }
    return null;
  }
}

const maxStock = 2147483647;

int? stockAmount(String raw, {int minimum = 0}) {
  final value = int.tryParse(raw.trim());
  if (value == null || value < minimum || value > maxStock) return null;
  return value;
}
