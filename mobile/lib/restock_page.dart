import 'package:material_ui/material_ui.dart';

import 'business_api.dart';
import 'companion_ui.dart';
import 'scanner_client.dart';

class RestockPage extends StatefulWidget {
  const RestockPage({super.key, required this.api, required this.shop});
  final BusinessApi api;
  final Json shop;
  @override
  State<RestockPage> createState() => _RestockPageState();
}

class _RestockPageState extends State<RestockPage> {
  final barcode = TextEditingController();
  final amount = TextEditingController();
  Json? product;
  Json? stock;
  bool busy = false;
  String? error;
  String? notice;
  String? operation;
  int? attemptedAmount;
  int? attemptedProduct;

  @override
  void dispose() {
    barcode.dispose();
    amount.dispose();
    super.dispose();
  }

  Future<void> find(String code) async {
    final value = code.trim();
    if (value.isEmpty || busy) return;
    setState(() {
      busy = true;
      error = null;
      notice = null;
      product = null;
      stock = null;
      amount.clear();
    });
    try {
      final found = await widget.api.lookup(widget.shop['id'] as int, value);
      final balance = await widget.api.stock(found['id'] as int);
      if (mounted) {
        setState(() {
          product = found;
          stock = balance;
        });
      }
    } on BusinessFailure catch (failure) {
      if (mounted) {
        setState(
          () => error = failure.status == 404
              ? 'Barcode is not registered in this shop.'
              : failure.message,
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> restock() async {
    final quantity = stockAmount(amount.text, minimum: 1);
    if (quantity == null) {
      setState(() => error = 'Enter a positive whole quantity.');
      return;
    }
    if (busy || product == null) return;
    if (operation == null ||
        attemptedAmount != quantity ||
        attemptedProduct != product!['id']) {
      attemptedProduct = product!['id'] as int;
      operation = newRequestId();
      attemptedAmount = quantity;
    }
    setState(() {
      busy = true;
      error = null;
      notice = null;
    });
    try {
      final updated = await widget.api.restock(
        product!['id'] as int,
        quantity,
        operation!,
      );
      if (mounted) {
        setState(() {
          stock = updated;
          operation = null;
          amount.clear();
          notice = 'Restock recorded.';
        });
      }
    } on BusinessFailure catch (failure) {
      if (mounted) setState(() => error = failure.message);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => ModuleScaffold(
    title: 'Restock',
    error: error,
    notice: notice,
    loading: busy,
    children: [
      Text(widget.shop['name'] as String),
      FilledButton.icon(
        onPressed: busy
            ? null
            : () async {
                final code = await scanBarcode(context);
                if (mounted && code != null) {
                  barcode.text = code;
                  await find(code);
                }
              },
        icon: const Icon(Icons.qr_code_scanner),
        label: const Text('Scan product'),
      ),
      TextField(
        controller: barcode,
        maxLength: 64,
        onChanged: (_) => setState(() {
          product = null;
          stock = null;
          amount.clear();
          error = notice = null;
        }),
        enabled: !busy,
        decoration: const InputDecoration(labelText: 'Barcode'),
      ),
      OutlinedButton(
        onPressed: busy ? null : () => find(barcode.text),
        child: const Text('Find product'),
      ),
      if (product != null) ...[
        Text(
          product!['name'] as String,
          style: Theme.of(context).textTheme.titleLarge,
        ),
        Text(
          stock!['stock_quantity'] == null
              ? 'Set opening stock before restocking.'
              : 'Current stock: ${stock!['stock_quantity']}',
        ),
        if (stock!['stock_quantity'] != null) ...[
          TextField(
            controller: amount,
            keyboardType: TextInputType.number,
            enabled: !busy,
            decoration: const InputDecoration(labelText: 'Received quantity'),
          ),
          FilledButton(
            onPressed: busy ? null : restock,
            child: const Text('Confirm restock'),
          ),
        ],
      ],
    ],
  );
}
