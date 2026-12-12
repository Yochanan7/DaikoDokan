import 'package:material_ui/material_ui.dart';

import 'business_api.dart';
import 'companion_ui.dart';

String receiptTime(dynamic value) =>
    '${(value as String).substring(0, 16).replaceFirst('T', ' ')} NPT';

class ReceiptsPage extends StatefulWidget {
  const ReceiptsPage({super.key, required this.api, required this.shop});
  final BusinessApi api;
  final Json shop;
  @override
  State<ReceiptsPage> createState() => _ReceiptsPageState();
}

class _ReceiptsPageState extends State<ReceiptsPage> {
  Json? history;
  int page = 1;
  bool busy = false;
  String? error;

  @override
  void initState() {
    super.initState();
    fetch(1);
  }

  Future<void> fetch(int next) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final list = await widget.api.object('receipts/', {
        'shop': '${widget.shop['id']}',
        'page': '$next',
      });
      if (mounted) {
        setState(() {
          history = list;
          page = next;
        });
      }
    } on BusinessFailure catch (failure) {
      if (mounted) setState(() => error = failure.message);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> preview(String id) async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final receipt = await widget.api.object('receipts/$id/');
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => ModuleScaffold(
            title: 'Receipt #$id',
            children: [
              Text(receipt['shop_name'] as String),
              Text(receiptTime(receipt['sold_at'])),
              ...(receipt['items'] as List).cast<Json>().map(
                (item) => ListTile(
                  title: Text(item['name'] as String),
                  subtitle: Text(
                    '${item['quantity']} × NPR ${item['unit_price']}',
                  ),
                  trailing: Text('NPR ${item['total']}'),
                ),
              ),
              Text(
                'Total NPR ${receipt['total']}',
                style: const TextStyle(fontWeight: FontWeight.bold),
              ),
            ],
          ),
        ),
      );
    } on BusinessFailure catch (failure) {
      if (mounted) setState(() => error = failure.message);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final rows = (history?['results'] as List?)?.cast<Json>() ?? [];
    return ModuleScaffold(
      title: 'Receipts',
      loading: busy,
      error: error,
      children: [
        Text(widget.shop['name'] as String),
        if (error != null)
          OutlinedButton(
            onPressed: busy ? null : () => fetch(page),
            child: const Text('Retry'),
          ),
        if (history != null && rows.isEmpty)
          const Text('No receipts for this shop.'),
        ...rows.map(
          (receipt) => ListTile(
            title: Text('Receipt #${receipt['id']}'),
            subtitle: Text(receiptTime(receipt['sold_at'])),
            trailing: Text('NPR ${receipt['total']}'),
            onTap: busy ? null : () => preview(receipt['id'] as String),
          ),
        ),
        if (history?['previous'] != null || history?['next'] != null)
          Wrap(
            spacing: 10,
            children: [
              OutlinedButton(
                onPressed: busy || history?['previous'] == null
                    ? null
                    : () => fetch(page - 1),
                child: const Text('Previous'),
              ),
              OutlinedButton(
                onPressed: busy || history?['next'] == null
                    ? null
                    : () => fetch(page + 1),
                child: const Text('Next'),
              ),
            ],
          ),
      ],
    );
  }
}
