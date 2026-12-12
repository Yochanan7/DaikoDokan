import 'package:material_ui/material_ui.dart';

import 'business_api.dart';
import 'companion_ui.dart';
import 'receipts_page.dart';
import 'scanner_client.dart';

class StocktakePage extends StatefulWidget {
  const StocktakePage({super.key, required this.api, required this.shop});
  final BusinessApi api;
  final Json shop;

  @override
  State<StocktakePage> createState() => _StocktakePageState();
}

class _StocktakePageState extends State<StocktakePage> {
  final barcode = TextEditingController();
  final physical = TextEditingController();
  final reason = TextEditingController();
  final counts = <int, Json>{};
  Json? snapshot;
  Json? history;
  int historyPage = 1;
  String? requestId;
  String? error;
  String? notice;
  bool busy = false;
  bool counting = false;
  bool reviewing = false;
  bool stale = false;

  String get path => 'shops/${widget.shop['id']}/stocktakes/';

  @override
  void initState() {
    super.initState();
    loadHistory(1);
  }

  @override
  void dispose() {
    barcode.dispose();
    physical.dispose();
    reason.dispose();
    super.dispose();
  }

  Future<void> loadHistory(int page) async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final result = await widget.api.object(path, {'page': '$page'});
      if (mounted) {
        setState(() {
          history = result;
          historyPage = page;
        });
      }
    } on BusinessFailure catch (failure) {
      if (mounted) setState(() => error = failure.message);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  void start() {
    setState(() {
      counting = true;
      reviewing = false;
      stale = false;
      requestId = null;
      error = null;
      notice = null;
      snapshot = null;
      counts.clear();
      reason.clear();
      barcode.clear();
      physical.clear();
    });
  }

  Future<void> lookup(String raw) async {
    final code = raw.trim();
    if (busy || code.isEmpty) return;
    setState(() {
      busy = true;
      error = null;
      snapshot = null;
    });
    try {
      final product = await widget.api.lookup(widget.shop['id'] as int, code);
      final stock = await widget.api.object(
        'inventory/${product['id']}/stocktake-snapshot/',
      );
      if (!mounted) return;
      setState(() {
        if (stock['stock_quantity'] == null) {
          error = 'Set opening stock before counting this product.';
        } else {
          snapshot = stock;
          physical.text = '${counts[stock['id']]?['physical'] ?? ''}';
        }
      });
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

  void recordCount() {
    final quantity = stockAmount(physical.text);
    if (quantity == null) {
      setState(
        () => error = 'Enter a whole physical quantity of zero or more.',
      );
      return;
    }
    final id = snapshot!['id'] as int;
    if (!counts.containsKey(id) && counts.length == 100) {
      setState(
        () =>
            error = 'Review this batch before counting more than 100 products.',
      );
      return;
    }
    setState(() {
      counts[id] = {
        'product': id,
        'name': snapshot!['name'],
        'expected': snapshot!['stock_quantity'],
        'physical': quantity,
        'revision': snapshot!['revision'],
      };
      snapshot = null;
      error = null;
      requestId = null;
      barcode.clear();
      physical.clear();
    });
  }

  Future<void> confirm() async {
    if (busy || stale || !reviewing) return;
    if (reason.text.trim().isEmpty) {
      setState(() => error = 'Enter a reason for the reviewed stocktake.');
      return;
    }
    requestId ??= newRequestId();
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await widget.api.post(path, {
        'request_id': requestId,
        'reason': reason.text.trim(),
        'counts': counts.values
            .map((count) => {...count}..remove('name'))
            .toList(),
      });
      if (!mounted) return;
      setState(() {
        counting = false;
        reviewing = false;
        counts.clear();
        notice = 'Stocktake confirmed. Adjustments were recorded.';
      });
      await loadHistory(1);
    } on BusinessFailure catch (failure) {
      if (mounted) {
        setState(() {
          stale = failure.status == 409;
          error = failure.message;
        });
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  String difference(Json count) {
    final delta = (count['physical'] as int) - (count['expected'] as int);
    if (delta == 0) return 'No discrepancy';
    return delta < 0 ? 'Shortage ${-delta}' : 'Surplus $delta';
  }

  @override
  Widget build(BuildContext context) {
    final entries = (history?['results'] as List?)?.cast<Json>() ?? [];
    return ModuleScaffold(
      title: 'Stocktaking',
      loading: busy,
      error: error,
      notice: notice,
      children: [
        Text(widget.shop['name'] as String),
        if (!counting) ...[
          FilledButton(
            onPressed: busy ? null : start,
            child: const Text('Start stocktake'),
          ),
          Text(
            'Confirmed counts',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          if (error != null)
            OutlinedButton(
              onPressed: busy ? null : () => loadHistory(historyPage),
              child: const Text('Retry'),
            ),
          if (history != null && entries.isEmpty)
            const Text('No stocktakes have been confirmed.'),
          ...entries.map(
            (row) => ExpansionTile(
              title: Text(row['reason'] as String),
              subtitle: Text(
                '${receiptTime(row['created_at'])} · ${row['confirmed_by']}',
              ),
              children: (row['counts'] as List)
                  .cast<Json>()
                  .map(
                    (count) => ListTile(
                      title: Text(count['name'] as String),
                      subtitle: Text(
                        'System ${count['expected']} · Counted ${count['physical']}',
                      ),
                      trailing: Text(difference(count)),
                    ),
                  )
                  .toList(),
            ),
          ),
          if (history?['previous'] != null || history?['next'] != null)
            Wrap(
              spacing: 10,
              children: [
                OutlinedButton(
                  onPressed: busy || history?['previous'] == null
                      ? null
                      : () => loadHistory(historyPage - 1),
                  child: const Text('Previous'),
                ),
                OutlinedButton(
                  onPressed: busy || history?['next'] == null
                      ? null
                      : () => loadHistory(historyPage + 1),
                  child: const Text('Next'),
                ),
              ],
            ),
        ] else ...[
          if (!reviewing) ...[
            FilledButton.icon(
              onPressed: busy
                  ? null
                  : () async {
                      final code = await scanBarcode(context);
                      if (mounted && code != null) {
                        barcode.text = code;
                        await lookup(code);
                      }
                    },
              icon: const Icon(Icons.qr_code_scanner),
              label: const Text('Scan product'),
            ),
            TextField(
              controller: barcode,
              enabled: !busy,
              maxLength: 64,
              onChanged: (_) => setState(() => snapshot = null),
              decoration: const InputDecoration(labelText: 'Barcode'),
            ),
            OutlinedButton(
              onPressed: busy ? null : () => lookup(barcode.text),
              child: const Text('Find product'),
            ),
            if (snapshot != null) ...[
              Text(
                '${snapshot!['name']} · System stock ${snapshot!['stock_quantity']}',
              ),
              TextField(
                controller: physical,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(
                  labelText: 'Physical quantity',
                ),
              ),
              FilledButton(
                onPressed: busy ? null : recordCount,
                child: const Text('Record count'),
              ),
            ],
          ] else
            const Text('Review discrepancies before changing inventory.'),
          ...counts.values.map(
            (count) => ListTile(
              title: Text(count['name'] as String),
              subtitle: Text(
                'System ${count['expected']} · Counted ${count['physical']}',
              ),
              trailing: Text(difference(count)),
            ),
          ),
          if (!reviewing) ...[
            FilledButton(
              onPressed: busy || counts.isEmpty
                  ? null
                  : () {
                      setState(() {
                        reviewing = true;
                        error = null;
                      });
                    },
              child: const Text('Review counts'),
            ),
            TextButton(
              onPressed: busy
                  ? null
                  : () => setState(() {
                      counting = false;
                      error = null;
                    }),
              child: const Text('Cancel stocktake'),
            ),
          ] else ...[
            TextField(
              controller: reason,
              enabled: !busy && !stale,
              maxLength: 255,
              decoration: const InputDecoration(
                labelText: 'Reason for this stocktake',
              ),
              onChanged: (_) => requestId = null,
            ),
            FilledButton(
              onPressed: busy || stale ? null : confirm,
              child: const Text('Confirm inventory adjustment'),
            ),
            if (stale)
              OutlinedButton(
                onPressed: busy ? null : start,
                child: const Text('Start a fresh count'),
              )
            else
              TextButton(
                onPressed: busy
                    ? null
                    : () => setState(() => reviewing = false),
                child: const Text('Back to counts'),
              ),
          ],
        ],
      ],
    );
  }
}
