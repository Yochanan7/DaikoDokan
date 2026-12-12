import 'package:material_ui/material_ui.dart';

import 'business_api.dart';
import 'companion_ui.dart';

class AddProductPage extends StatefulWidget {
  const AddProductPage({super.key, required this.api, required this.shop});
  final BusinessApi api;
  final Json shop;

  @override
  State<AddProductPage> createState() => _AddProductPageState();
}

class _AddProductPageState extends State<AddProductPage> {
  final barcode = TextEditingController();
  final name = TextEditingController();
  final price = TextEditingController();
  final opening = TextEditingController();
  bool busy = false;
  String? checked;
  String? error;
  String? notice;

  @override
  void dispose() {
    barcode.dispose();
    name.dispose();
    price.dispose();
    opening.dispose();
    super.dispose();
  }

  Future<void> check() async {
    final code = barcode.text.trim();
    if (busy || code.isEmpty) return;
    setState(() {
      busy = true;
      error = null;
      notice = null;
      checked = null;
    });
    try {
      final existing = await widget.api.lookup(widget.shop['id'] as int, code);
      if (mounted) {
        setState(
          () => error =
              'Barcode already belongs to ${existing['name']} in this shop.',
        );
      }
    } on BusinessFailure catch (failure) {
      if (!mounted) return;
      setState(() {
        if (failure.status == 404) {
          checked = code;
          notice = 'Barcode available.';
        } else {
          error = failure.message;
        }
      });
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> save() async {
    if (busy || checked == null || checked != barcode.text.trim()) return;
    final productName = name.text.trim();
    final amount = price.text.trim();
    final stock = opening.text.trim();
    final openingQuantity = stockAmount(stock);
    if (productName.isEmpty ||
        !RegExp(r'^\d{1,8}(\.\d{1,2})?$').hasMatch(amount) ||
        (stock.isNotEmpty && openingQuantity == null)) {
      setState(
        () => error = 'Enter a product name, a valid NPR price, and an optional whole opening quantity.',
      );
      return;
    }
    setState(() {
      busy = true;
      error = null;
      notice = null;
    });
    try {
      final product = await widget.api.post('products/', {
        'shop': widget.shop['id'],
        'name': productName,
        'price': amount,
        'barcode': checked,
        'opening_quantity': ?openingQuantity,
      });
      if (!mounted) return;
      setState(() {
        notice = '${product['name']} added to the catalog.';
        barcode.clear();
        name.clear();
        price.clear();
        opening.clear();
        checked = null;
      });
    } on BusinessFailure catch (failure) {
      if (mounted) setState(() => error = failure.message);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => ModuleScaffold(
    title: 'Add Product',
    loading: busy,
    error: error,
    notice: notice,
    children: [
      Text(widget.shop['name'] as String),
      FilledButton.icon(
        onPressed: busy
            ? null
            : () async {
                final code = await scanBarcode(context);
                if (mounted && code != null) {
                  barcode.text = code;
                  await check();
                }
              },
        icon: const Icon(Icons.qr_code_scanner),
        label: const Text('Scan barcode'),
      ),
      TextField(
        controller: barcode,
        enabled: !busy,
        maxLength: 64,
        decoration: const InputDecoration(labelText: 'Barcode'),
        onChanged: (_) => setState(() {
          checked = null;
          notice = null;
          error = null;
        }),
      ),
      OutlinedButton(
        onPressed: busy ? null : check,
        child: const Text('Check barcode'),
      ),
      TextField(
        controller: name,
        enabled: !busy,
        maxLength: 150,
        decoration: const InputDecoration(labelText: 'Product name'),
      ),
      TextField(
        controller: price,
        enabled: !busy,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        decoration: const InputDecoration(labelText: 'Selling price (NPR)'),
      ),
      TextField(
        controller: opening,
        enabled: !busy,
        keyboardType: TextInputType.number,
        decoration: const InputDecoration(
          labelText: 'Opening quantity (optional)',
        ),
      ),
      FilledButton(
        onPressed: busy || checked == null ? null : save,
        child: const Text('Save product'),
      ),
    ],
  );
}
