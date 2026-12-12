import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import 'business_api.dart';
import 'companion_ui.dart';

DateTime kathmanduDate(DateTime instant) {
  final nepal = instant.toUtc().add(const Duration(hours: 5, minutes: 45));
  return DateTime(nepal.year, nepal.month, nepal.day);
}

String apiDate(DateTime date) =>
    '${date.year.toString().padLeft(4, '0')}-${date.month.toString().padLeft(2, '0')}-${date.day.toString().padLeft(2, '0')}';

class AnalyticsPage extends StatefulWidget {
  const AnalyticsPage({super.key, required this.api, required this.shop});
  final BusinessApi api;
  final Json shop;
  @override
  State<AnalyticsPage> createState() => _AnalyticsPageState();
}

class _AnalyticsPageState extends State<AnalyticsPage> {
  late DateTimeRange range;
  Json? analytics;
  Json? stories;
  Json? today;
  List<Json> lowStock = [];
  bool busy = false;
  String? error;

  @override
  void initState() {
    super.initState();
    final date = kathmanduDate(DateTime.now());
    range = DateTimeRange(
      start: date.subtract(const Duration(days: 6)),
      end: date,
    );
    load();
  }

  Future<void> load() async {
    if (busy) return;
    final id = widget.shop['id'];
    final date = apiDate(kathmanduDate(DateTime.now()));
    final period = {
      'shop': '$id',
      'start_date': apiDate(range.start),
      'end_date': apiDate(range.end),
    };
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final data = await Future.wait([
        widget.api.object('analytics/summary/', period),
        widget.api.object('analytics/stories/', period),
        widget.api.object('analytics/summary/', {
          'shop': '$id',
          'start_date': date,
          'end_date': date,
        }),
        widget.api.list('inventory/', {'shop': '$id'}),
      ]);
      if (!mounted) return;
      final inventory = data[3] as List<Json>;
      setState(() {
        analytics = data[0] as Json;
        stories = data[1] as Json;
        today = (data[2] as Json)['summary'] as Json;
        lowStock =
            inventory
                .where(
                  (item) =>
                      item['shop'] == id &&
                      item['stock_quantity'] is int &&
                      (item['stock_quantity'] as int) <= 5,
                )
                .toList()
              ..sort(
                (a, b) => (a['stock_quantity'] as int).compareTo(
                  b['stock_quantity'] as int,
                ),
              );
      });
    } on BusinessFailure catch (failure) {
      if (mounted) {
        setState(
          () => error = failure.offline
              ? 'Offline. ${failure.message}'
              : failure.message,
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> selectDates() async {
    final selection = await showDateRangePicker(
      context: context,
      firstDate: DateTime(1900),
      lastDate: kathmanduDate(DateTime.now()),
      initialDateRange: range,
    );
    if (!mounted || selection == null) return;
    setState(() {
      range = selection;
      analytics = null;
      stories = null;
    });
    await load();
  }

  @override
  Widget build(BuildContext context) {
    final ranking =
        (analytics?['product_ranking'] as List?)?.cast<Json>().toList() ?? [];
    ranking.sort(
      (a, b) => (b['total_units'] as int).compareTo(a['total_units'] as int),
    );
    final points = (analytics?['daily_revenue'] as List?)?.cast<Json>() ?? [];
    final recommendations =
        (stories?['recommendations'] as List?)?.cast<Json>() ?? [];
    final insights = stories?['sales'] as Json?;
    return ModuleScaffold(
      title: 'Analytics',
      loading: busy,
      error: error,
      children: [
        Text(widget.shop['name'] as String),
        if (error != null)
          OutlinedButton(
            onPressed: busy ? null : load,
            child: const Text('Retry'),
          ),
        if (today != null) ...[
          Text(
            'Today in Kathmandu',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          Text(
            'NPR ${today!['total_revenue']} · ${today!['total_transactions']} transactions',
          ),
        ],
        OutlinedButton.icon(
          onPressed: busy ? null : selectDates,
          icon: const Icon(Icons.calendar_today),
          label: Text('${apiDate(range.start)} to ${apiDate(range.end)}'),
        ),
        if (analytics != null) ...[
          const Text(
            'Daily revenue',
            style: TextStyle(fontWeight: FontWeight.bold),
          ),
          if (points.isEmpty)
            const Text('No sales in this date range.')
          else ...[
            Semantics(
              label: 'Daily revenue chart. Values are available below.',
              child: SizedBox(
                height: 130,
                child: CustomPaint(painter: _RevenueChart(points)),
              ),
            ),
            ExpansionTile(
              title: const Text('Daily values'),
              children: points
                  .map(
                    (point) => ListTile(
                      dense: true,
                      title: Text(point['day'] as String),
                      trailing: Text('NPR ${point['total_revenue']}'),
                    ),
                  )
                  .toList(),
            ),
          ],
          const Text(
            'Best-selling products',
            style: TextStyle(fontWeight: FontWeight.bold),
          ),
          if (ranking.isEmpty) const Text('No best sellers for this period.'),
          ...ranking
              .take(5)
              .map(
                (item) => Text(
                  '${item['product__name']} · ${item['total_units']} units',
                ),
              ),
          const Text(
            'Low stock',
            style: TextStyle(fontWeight: FontWeight.bold),
          ),
          if (lowStock.isEmpty)
            const Text('No tracked products at five units or fewer.'),
          ...lowStock.map(
            (item) => Text('${item['name']} · ${item['stock_quantity']} units'),
          ),
        ],
        if (insights != null) ...[
          Text(
            insights['title'] as String,
            style: const TextStyle(fontWeight: FontWeight.bold),
          ),
          Text(insights['message'] as String),
          ...recommendations.map(
            (entry) => ListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(entry['title'] as String),
              subtitle: Text(entry['message'] as String),
            ),
          ),
        ],
      ],
    );
  }
}

class _RevenueChart extends CustomPainter {
  const _RevenueChart(this.points);
  final List<Json> points;

  @override
  void paint(Canvas canvas, Size size) {
    final first = DateTime.parse(points.first['day'] as String);
    final last = DateTime.parse(points.last['day'] as String);
    final days = math.max(1, last.difference(first).inDays);
    final values = points
        .map((point) => double.parse('${point['total_revenue']}'))
        .toList();
    final peak = math.max(1.0, values.reduce(math.max));
    final baseline = size.height - 8;
    final paint = Paint()
      ..color = Colors.black
      ..strokeWidth = 2;
    canvas.drawLine(
      Offset(8, baseline),
      Offset(size.width - 8, baseline),
      Paint()..color = const Color(0xffbdbdbd),
    );
    Offset? previous;
    for (var index = 0; index < points.length; index++) {
      final day = DateTime.parse(points[index]['day'] as String);
      final x = 8 + (size.width - 16) * day.difference(first).inDays / days;
      final y = baseline - (baseline - 8) * values[index] / peak;
      final position = Offset(x, y);
      if (previous != null) canvas.drawLine(previous, position, paint);
      canvas.drawCircle(position, 3, paint);
      previous = position;
    }
  }

  @override
  bool shouldRepaint(_RevenueChart oldDelegate) => oldDelegate.points != points;
}
