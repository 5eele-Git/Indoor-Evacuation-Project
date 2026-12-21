import 'dart:async';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

const base = String.fromEnvironment('API', defaultValue: 'http://10.0.2.2:8765');
const colors = {'dijkstra': Colors.blue, 'weighted': Colors.orange, 'fuzzy': Colors.green};

void main() => runApp(const MaterialApp(home: Home()));

class Home extends StatefulWidget {
  const Home({super.key});
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> {
  int id = 1, floor = 0, step = 0;
  int seedSet = 1;
  String filter = 'all';
  Set<String> algos = {'fuzzy'};
  List<int> ids = List.generate(63, (i) => i + 1);
  Map<String, dynamic>? data;
  String? error;
  Timer? timer;

  List<String> get shown => [for (final a in colors.keys) if (algos.contains(a)) a];
  List pathOf(String a) => data!['routes'][a]['path'];
  int get maxSteps => shown.isEmpty ? 0 : shown.map((a) => pathOf(a).length - 1).reduce((x, y) => x > y ? x : y);

  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void dispose() {
    timer?.cancel();
    super.dispose();
  }

  void reset() {
    timer?.cancel();
    setState(() => step = 0);
  }

  void forward() {
    if (data == null || shown.isEmpty || step >= maxSteps) {
      timer?.cancel();
      return;
    }
    setState(() {
      step++;
      final lead = pathOf(shown.first);
      floor = lead[step < lead.length ? step : lead.length - 1][0];
    });
  }

  Future<void> load() async {
    reset();
    setState(() { data = null; error = null; });
    final wanted = id, wantedSet = seedSet;
    try {
      final r = await http.get(Uri.parse('$base/scenario/$wanted?s=$wantedSet')).timeout(const Duration(seconds: 10));
      if (r.statusCode != 200) throw Exception('HTTP ${r.statusCode}');
      if (!mounted || wanted != id || wantedSet != seedSet) return;
      setState(() { data = jsonDecode(r.body); floor = data!['start'][0]; });
    } catch (e) {
      if (mounted) setState(() => error = 'Backend unavailable: $e');
    }
  }

  Future<void> inspect(Offset p, double cell) async {
    final x = p.dx ~/ cell, y = p.dy ~/ cell;
    List path = [];
    var i = -1;
    for (final a in shown.reversed) {          // prefer the fuzzy route, which the reasoning describes
      final q = pathOf(a), k = q.indexWhere((n) => n[0] == floor && n[1] == x && n[2] == y);
      if (k >= 0 && q.length >= 2) { path = q; i = k; break; }
    }
    if (i < 0) return;
    final j = i == path.length - 1 ? i - 1 : i;
    String text;
    try {
      final r = await http.get(Uri.parse('$base/reasoning/$id?u=${path[j].join(",")}&v=${path[j + 1].join(",")}&s=$seedSet'));
      final d = jsonDecode(r.body);
      text = 'Inputs: ${d['inputs']}\nSafety: ${d['safety']}\nCost: ${d['cost']}\n';
      for (final m in ['A', 'B', 'top']) {
        final t = d['trace'][m];
        text += '\n$m: output ${t['output']}\nmemberships ${t['memberships']}\n'
            'fired [term a, term b, result, strength] ${t['fired']}\n';
      }
    } catch (e) {
      text = 'Could not load reasoning: $e';
    }
    if (!mounted) return;
    showModalBottomSheet(context: context, builder: (_) =>
        SingleChildScrollView(padding: const EdgeInsets.all(16), child: Text(text)));
  }

  Future<void> applyFilter(int s, String f) async {
    var list = List.generate(63, (i) => i + 1);
    try {
      if (f != 'all') {
        final r = await http.get(Uri.parse('$base/differences?s=$s'));
        list = List<int>.from(jsonDecode(r.body)[f]);
      }
    } catch (e) {
      if (mounted) setState(() { data = null; error = 'Backend unavailable: $e'; });
      return;
    }
    if (!mounted) return;
    if (list.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('No scenarios differ')));
      return;
    }
    seedSet = s;
    filter = f;
    ids = list;
    pick(ids.contains(id) ? id : ids.first);
  }

  void pick(int n) {
    id = n;
    load();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Evacuation demo')),
        body: data == null
            ? Center(child: error == null
                ? const CircularProgressIndicator()
                : TextButton(onPressed: load, child: Text('$error\nTap to retry')))
            : ListView(padding: const EdgeInsets.all(8), children: [
                Row(children: [
                  IconButton(onPressed: ids.indexOf(id) > 0 ? () => pick(ids[ids.indexOf(id) - 1]) : null, icon: const Icon(Icons.chevron_left)),
                  Text('Scenario $id (${data!['category']})'),
                  IconButton(onPressed: ids.indexOf(id) < ids.length - 1 ? () => pick(ids[ids.indexOf(id) + 1]) : null, icon: const Icon(Icons.chevron_right)),
                ]),
                Wrap(spacing: 12, children: [
                  DropdownButton<int>(value: seedSet, onChanged: (v) => applyFilter(v!, filter), items: [
                    for (var s = 1; s <= 10; s++) DropdownMenuItem(value: s, child: Text('Seed set $s'))
                  ]),
                  DropdownButton<String>(value: filter, onChanged: (v) => applyFilter(seedSet, v!), items: const [
                    DropdownMenuItem(value: 'all', child: Text('All scenarios')),
                    DropdownMenuItem(value: 'any', child: Text('Any routes differ')),
                    DropdownMenuItem(value: 'weighted_fuzzy', child: Text('Weighted vs fuzzy differ')),
                  ]),
                ]),
                Wrap(spacing: 6, children: [
                  for (final a in colors.keys)
                    FilterChip(
                      label: Text(a),
                      selected: algos.contains(a),
                      selectedColor: colors[a]!.withOpacity(.3),
                      onSelected: (on) { on ? algos.add(a) : algos.remove(a); reset(); }),
                  for (var f = 0; f < data!['floors'].length; f++)
                    ChoiceChip(label: Text('Floor $f'), selected: f == floor, onSelected: (_) => setState(() => floor = f)),
                ]),
                LayoutBuilder(builder: (_, c) {
                  final cell = c.maxWidth / data!['floors'][0][0].length;
                  return GestureDetector(
                    onTapUp: (t) => inspect(t.localPosition, cell),
                    child: CustomPaint(
                        size: Size(c.maxWidth, cell * data!['floors'][0].length),
                        painter: Plan(data!, floor, shown, step)),
                  );
                }),
                Row(mainAxisAlignment: MainAxisAlignment.center, children: [
                  IconButton(icon: const Icon(Icons.play_arrow), onPressed: () {
                    timer?.cancel();
                    timer = Timer.periodic(const Duration(milliseconds: 400), (_) => forward());
                  }),
                  IconButton(icon: const Icon(Icons.pause), onPressed: () => timer?.cancel()),
                  IconButton(icon: const Icon(Icons.skip_next), onPressed: forward),
                  IconButton(icon: const Icon(Icons.replay), onPressed: reset),
                ]),
                for (final e in data!['routes'].entries)
                  if (algos.contains(e.key))
                  Text('${e.key}: distance ${e.value['distance']}, smoke ${e.value['smoke']}, '
                      'crowd ${e.value['crowd']}, block ${e.value['block']}, ${e.value['ms']} ms'),
              ]),
      );
}

class Plan extends CustomPainter {
  Plan(this.d, this.floor, this.algos, this.step);
  final Map<String, dynamic> d;
  final int floor, step;
  final List<String> algos;

  @override
  void paint(Canvas canvas, Size size) {
    final List rows = d['floors'][floor];
    final s = size.width / rows[0].length;
    final ex = {for (final e in d['exits']) '${e['at'][0]},${e['at'][1]},${e['at'][2]}': (e['integrity'] as num).toDouble()};
    Offset mid(List n, [Offset o = Offset.zero]) => Offset((n[1] + .5) * s, (n[2] + .5) * s) + o;
    for (var y = 0; y < rows.length; y++) {
      for (var x = 0; x < rows[y].length; x++) {
        final String c = rows[y][x];
        final rect = Rect.fromLTWH(x * s, y * s, s, s);
        var color = c == '#' ? Colors.black87 : Colors.grey.shade200;
        final h = d['heat']['$floor,$x,$y'];
        if (h != null) color = Color.lerp(Colors.yellow.shade200, Colors.red, (h as num).toDouble())!;
        if (c == 'E') {
          final dmg = 1 - (ex['$floor,$x,$y'] ?? 1.0);
          if (dmg > 0) color = Color.lerp(Colors.yellow.shade200, Colors.red, dmg)!;
        }
        final locked = d['locked'].contains('$floor,$x,$y');
        canvas.drawRect(rect, Paint()..color = locked ? Colors.brown : color);
        if ('EDS'.contains(c)) {
          final t = TextPainter(
              text: TextSpan(text: c, style: TextStyle(color: Colors.black, fontSize: s * .7)),
              textDirection: TextDirection.ltr)..layout();
          t.paint(canvas, rect.topLeft + Offset(s * .25, s * .1));
        }
      }
    }
    for (var k = 0; k < algos.length; k++) {
      final a = algos[k];
      final List p = d['routes'][a]['path'];
      final shift = (k - (algos.length - 1) / 2) * s * .14;   // keeps overlapping routes visible
      final o = Offset(shift, shift);
      for (var i = 1; i < p.length; i++) {
        if (p[i][0] == floor && p[i - 1][0] == floor) {
          canvas.drawLine(mid(p[i - 1], o), mid(p[i], o), Paint()..color = colors[a]!..strokeWidth = 3);
        }
      }
      final List at = p.isEmpty ? d['start'] : p[step < p.length ? step : p.length - 1];
      if (at[0] == floor) {
        canvas.drawCircle(mid(at, o), s * .35, Paint()..color = colors[a]!);
        canvas.drawCircle(mid(at, o), s * .35, Paint()..color = Colors.black..style = PaintingStyle.stroke..strokeWidth = 1.5);
      }
    }
    if (algos.isEmpty && d['start'][0] == floor) canvas.drawCircle(mid(d['start']), s * .35, Paint()..color = Colors.purple);
  }

  @override
  bool shouldRepaint(Plan old) => true;
}
