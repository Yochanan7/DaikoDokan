import 'dart:convert';

import 'package:daiko_scanner/business_api.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  test('refuses a misrouted login before sending a password', () async {
    for (final body in ['{}', '[]', '<html>Wrong server</html>']) {
      final api = BusinessApi(
        Uri.parse('https://shop.example'),
        MockClient((request) async {
          expect(request.method, 'GET');
          return http.Response(body, 200);
        }),
      );
      await expectLater(
        api.signIn('owner', 'example'),
        throwsA(isA<BusinessFailure>()),
      );
      api.close();
    }
  });
  test(
    'rejects network HTTP and user info and normalizes local development',
    () {
      for (final address in [
        'http://shop.example',
        'https://bad host',
        'https://example.org:70000',
        'not a URL',
        'https://',
      ]) {
        expect(BusinessApi.serverOrigin(address), isNull);
      }
      expect(BusinessApi.serverOrigin('https://user@shop.example'), isNull);
      expect(BusinessApi.serverOrigin('https://shop.example/other'), isNull);
      expect(
        BusinessApi.serverOrigin('http://localhost:5173').toString(),
        'http://127.0.0.1:5173',
      );
      expect(stockAmount('0', minimum: 1), isNull);
      expect(stockAmount('2147483648'), isNull);
    },
  );

  test(
    'uses rotated CSRF and session cookies for shop inventory operations',
    () async {
      final client = MockClient((request) async {
        expect(request.followRedirects, isFalse);
        final path = request.url.path;
        if (path.endsWith('/csrf/')) {
          return http.Response(
            '{"csrfToken":"first"}',
            200,
            headers: {'set-cookie': 'csrftoken=first; Path=/'},
          );
        }
        if (path.endsWith('/login/')) {
          expect(request.headers['cookie'], 'csrftoken=first');
          expect(request.headers['x-csrftoken'], 'first');
          expect(request.headers['origin'], 'https://shop.example');
          return http.Response(
            '{"csrfToken":"second"}',
            200,
            headers: {
              'set-cookie': 'csrftoken=second; Path=/, sessionid=secret; Expires=Mon, 28 Dec 2026 10:00:00 GMT',
            },
          );
        }
        expect(request.headers['cookie'], contains('sessionid=secret'));
        if (path.endsWith('/me/')) {
          return http.Response('{"canAccessBusiness":true}', 200);
        }
        if (path.endsWith('/shops/')) {
          return http.Response('[{"id":17,"name":"Shop"}]', 200);
        }
        expect(request.headers['x-csrftoken'], 'second');
        expect(jsonDecode(request.body), {
          'quantity': 3,
          'operation_id': 'attempt',
        });
        return http.Response('{"stock_quantity":8}', 200);
      });
      final api = BusinessApi(Uri.parse('https://shop.example'), client);
      expect(await api.signIn('owner', 'password'), [
        {'id': 17, 'name': 'Shop'},
      ]);
      expect(await api.restock(1, 3, 'attempt'), {'stock_quantity': 8});
      api.close();
    },
  );
}
