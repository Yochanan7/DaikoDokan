import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'add_product_page.dart';
import 'analytics_page.dart';
import 'business_api.dart';
import 'companion_ui.dart';
import 'invoice_scanner_page.dart';
import 'receipts_page.dart';
import 'restock_page.dart';
import 'scanner_page.dart';
import 'stocktake_page.dart';

class CompanionHome extends StatefulWidget {
  const CompanionHome({super.key});

  @override
  State<CompanionHome> createState() => _CompanionHomeState();
}

class _CompanionHomeState extends State<CompanionHome> {
  BusinessApi? api;
  List<Json> shops = [];
  int? selected;

  @override
  void dispose() {
    api?.close();
    super.dispose();
  }

  Future<void> signIn() async {
    final session = await Navigator.of(context)
        .push<({BusinessApi api, List<Json> shops})>(
          MaterialPageRoute(builder: (_) => const _SignInPage()),
        );
    if (!mounted || session == null) return;
    setState(() {
      api = session.api;
      shops = session.shops;
      selected = shops.firstOrNull?['id'] as int?;
    });
  }

  Future<void> signOut() async {
    final active = api;
    setState(() {
      api = null;
      shops = [];
      selected = null;
    });
    try {
      await active?.signOut();
    } on BusinessFailure {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Signed out on this phone. Server was unavailable.'),
          ),
        );
      }
    } finally {
      active?.close();
    }
  }

  Future<void> open(Widget Function(BusinessApi, Json) page) async {
    if (api == null) await signIn();
    if (!mounted || api == null || selected == null) return;
    final shop = shops.firstWhere((shop) => shop['id'] == selected);
    await Navigator.of(context)
        .push(MaterialPageRoute(builder: (_) => page(api!, shop)));
  }

  @override
  Widget build(BuildContext context) => ModuleScaffold(
    title: 'Daiko Dokan',
    children: [
      if (api == null)
        OutlinedButton(
          onPressed: signIn,
          child: const Text('Sign in for business tools'),
        )
      else ...[
        if (shops.isEmpty)
          const Text('Create a shop in Daiko Dokan first.')
        else
          InputDecorator(
            decoration: const InputDecoration(labelText: 'Active shop'),
            child: DropdownButton<int>(
              value: selected,
              isExpanded: true,
              underline: const SizedBox(),
              items: shops
                  .map(
                    (shop) => DropdownMenuItem(
                      value: shop['id'] as int,
                      child: Text(shop['name'] as String),
                    ),
                  )
                  .toList(),
              onChanged: (value) => setState(() => selected = value),
            ),
          ),
        TextButton(onPressed: signOut, child: const Text('Sign out')),
      ],
      ListTile(
        leading: const Icon(Icons.qr_code_scanner),
        title: const Text('Scan & Sell'),
        subtitle: const Text('Preview offline or pair with the web cart'),
        trailing: const Icon(Icons.chevron_right),
        onTap: () =>
            Navigator.of(context)
                .push(MaterialPageRoute(builder: (_) => const ScannerPage())),
      ),
      ListTile(
        leading: const Icon(Icons.inventory_2_outlined),
        title: const Text('Restock'),
        trailing: const Icon(Icons.chevron_right),
        onTap: () => open((api, shop) => RestockPage(api: api, shop: shop)),
      ),
      ListTile(
        leading: const Icon(Icons.add_box_outlined),
        title: const Text('Add Product'),
        trailing: const Icon(Icons.chevron_right),
        onTap: () => open((api, shop) => AddProductPage(api: api, shop: shop)),
      ),
      ListTile(
        leading: const Icon(Icons.document_scanner_outlined),
        title: const Text('Invoice Scanner'),
        trailing: const Icon(Icons.chevron_right),
        onTap: () =>
            open((api, shop) => InvoiceScannerPage(api: api, shop: shop)),
      ),
      ListTile(
        leading: const Icon(Icons.fact_check_outlined),
        title: const Text('Stocktaking'),
        trailing: const Icon(Icons.chevron_right),
        onTap: () => open((api, shop) => StocktakePage(api: api, shop: shop)),
      ),
      ListTile(
        leading: const Icon(Icons.receipt_long_outlined),
        title: const Text('Receipts'),
        trailing: const Icon(Icons.chevron_right),
        onTap: () => open((api, shop) => ReceiptsPage(api: api, shop: shop)),
      ),
      ListTile(
        leading: const Icon(Icons.show_chart),
        title: const Text('Analytics'),
        trailing: const Icon(Icons.chevron_right),
        onTap: () => open((api, shop) => AnalyticsPage(api: api, shop: shop)),
      ),
    ],
  );
}

class _SignInPage extends StatefulWidget {
  const _SignInPage();
  @override
  State<_SignInPage> createState() => _SignInPageState();
}

class _SignInPageState extends State<_SignInPage> {
  final server = TextEditingController(
    text:
        BusinessApi.serverOrigin(const String.fromEnvironment('DAIKO_ORIGIN'))
            ?.origin ??
        '',
  );
  final username = TextEditingController();
  final password = TextEditingController();
  bool busy = false;
  String? error;

  @override
  void dispose() {
    server.dispose();
    username.dispose();
    password.dispose();
    super.dispose();
  }

  Future<void> submit() async {
    final origin = BusinessApi.serverOrigin(server.text);
    if (origin == null ||
        username.text.trim().isEmpty ||
        password.text.isEmpty) {
      setState(
        () => error =
            'Enter a trusted HTTPS server address, username, and password.',
      );
      return;
    }
    final api = BusinessApi(origin, http.Client());
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final shops = await api.signIn(username.text.trim(), password.text);
      if (!mounted) {
        api.close();
        return;
      }
      Navigator.of(context).pop((api: api, shops: shops));
    } on BusinessFailure catch (failure) {
      api.close();
      if (mounted) {
        setState(() {
          error = failure.message;
          busy = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => ModuleScaffold(
    title: 'Sign in',
    loading: busy,
    error: error,
    children: [
      TextField(
        controller: server,
        enabled: !busy,
        keyboardType: TextInputType.url,
        decoration: const InputDecoration(
          labelText: 'Daiko Dokan server address',
          hintText: 'https://your-shop.example',
          helperText: 'Use your trusted HTTPS address. For local development use ADB reverse and 127.0.0.1.',
          helperMaxLines: 3,
        ),
      ),
      TextField(
        controller: username,
        enabled: !busy,
        decoration: const InputDecoration(labelText: 'Username'),
      ),
      TextField(
        controller: password,
        enabled: !busy,
        obscureText: true,
        decoration: const InputDecoration(labelText: 'Password'),
      ),
      FilledButton(
        onPressed: busy ? null : submit,
        child: const Text('Sign in'),
      ),
    ],
  );
}
