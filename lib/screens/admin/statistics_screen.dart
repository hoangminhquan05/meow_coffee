import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/enums.dart';
import '../../models/order.dart';
import '../../providers/session_provider.dart';
import '../../services/revenue_repository.dart';
import '../../services/report_snapshot.dart';
import '../../services/revenue_stats.dart';
import '../../services/user_names.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../widgets/date_range_bar.dart';
import '../../widgets/meow_ui.dart';
import '../orders/order_history_screen.dart';

class StatisticsScreen extends StatefulWidget {
  final RevenueRepository repository;
  const StatisticsScreen({
    super.key,
    this.repository = const RevenueRepository(),
  });
  @override
  State<StatisticsScreen> createState() => _StatisticsScreenState();
}

class _StatisticsScreenState extends State<StatisticsScreen> {
  DayRange _range = DayRange.today();
  String? _sellerId;
  String _sellerName = '';
  OrderChannel? _channel;
  String? _sessionKey;
  ReportSnapshot? _report, _refunds;
  String? _error, _refundError;
  bool _loading = false, _refundLoading = false;
  final _requests = ReportRequest(), _refundRequests = ReportRequest();
  final Map<String, String> _currentNames = {};
  final Set<String> _namesRequested = {};

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final session = context.watch<SessionProvider>();
    final key = '${session.uid}|${session.user?.role}';
    if (_sessionKey == key) return;
    _requests.invalidate();
    _refundRequests.invalidate();
    _sessionKey = key;
    _report = null;
    _refunds = null;
    _sellerId = null;
    _sellerName = '';
    _channel = null;
    _currentNames.clear();
    _namesRequested.clear();
    _error = null;
    _refundError = null;
    _loading = false;
    _refundLoading = false;
    if (session.isSeller) _reload();
  }

  @override
  void dispose() {
    _requests.invalidate();
    _refundRequests.invalidate();
    super.dispose();
  }

  Future<void> _loadOrders() async {
    final session = context.read<SessionProvider>();
    if (!session.isSeller) return;
    final request = _requests.begin();
    final range = _range;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await widget.repository.orders(
        range.from,
        range.to,
        session.isAdmin ? null : session.uid,
      );
      if (!mounted || !_requests.accepts(request)) return;
      setState(() {
        _report = result;
        _loading = false;
      });
      if (session.isAdmin) _loadNames(result.orders);
    } catch (e) {
      if (mounted && _requests.accepts(request)) {
        setState(() {
          _error = 'Không tải được báo cáo: $e';
          _loading = false;
        });
      }
    }
  }

  Future<void> _loadRefunds() async {
    if (!context.read<SessionProvider>().isAdmin) return;
    final request = _refundRequests.begin();
    setState(() {
      _refundLoading = true;
      _refundError = null;
    });
    try {
      final result = await widget.repository.refunds();
      if (mounted && _refundRequests.accepts(request)) {
        setState(() {
          _refunds = result;
          _refundLoading = false;
        });
      }
    } catch (e) {
      if (mounted && _refundRequests.accepts(request)) {
        setState(() {
          _refundError = 'Không tải được khoản chờ hoàn: $e';
          _refundLoading = false;
        });
      }
    }
  }

  void _loadNames(List<Order> orders) {
    final missing = sellerChoices(
      orders,
      _currentNames,
    ).keys.where((id) => _namesRequested.add(id)).toList();
    if (missing.isEmpty) return;
    final key = _sessionKey;
    widget.repository.names(missing).then((names) {
      if (mounted && key == _sessionKey) {
        setState(() => _currentNames.addAll(names));
      }
    });
  }

  Future<void> _reload() => Future.wait([_loadOrders(), _loadRefunds()]);

  Future<void> _open(String route, {Object? arguments}) async {
    await Navigator.pushNamed(context, route, arguments: arguments);
    if (mounted) await _reload();
  }

  Future<void> _history({
    CancelGroup? cancellation,
    IncidentGroup? incident,
    bool progress = false,
    bool needsCheck = false,
  }) async {
    if (_report == null) return;
    await _open(
      '/order_history',
      arguments: OrderHistoryArgs(
        initialRange: _range,
        ownerId: context.read<SessionProvider>().uid,
        ownerRole: context.read<SessionProvider>().user?.role,
        snapshot: _report,
        filter: OrderFilter(
          channel: _channel,
          handlerId: _sellerId,
          cancellation: cancellation,
          incident: incident,
          onlyInProgress: progress,
          onlyNeedsCheck: needsCheck,
        ),
      ),
    );
  }

  Widget _panel(String title, List<Widget> children) => Padding(
    padding: const EdgeInsets.only(top: 12),
    child: DefaultTextStyle.merge(
      style: const TextStyle(fontSize: 13, height: 1.45),
      child: MeowSection(title: title, children: children),
    ),
  );

  static const _noteStyle =
      TextStyle(fontSize: 12, color: AppColors.muted, height: 1.4);

  Widget _link(String text, VoidCallback onTap) => Material(
    color: Colors.transparent,
    child: InkWell(
      onTap: onTap,
      child: ConstrainedBox(
        constraints: const BoxConstraints(minHeight: 44),
        child: Row(
          children: [
            Expanded(
              child: Text(
                text,
                style: const TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w600,
                  color: AppColors.ink,
                  height: 1.4,
                ),
              ),
            ),
            const SizedBox(width: 8),
            const Icon(Icons.chevron_right_rounded, color: AppColors.brand),
          ],
        ),
      ),
    ),
  );

  Future<void> _showCancellations(RevenueStats stats) async {
    final source = _report;
    final range = _range;
    final channel = _channel;
    final handlerId = _sellerId;
    final sessionKey = _sessionKey;
    final session = context.read<SessionProvider>();
    final ownerId = session.uid;
    final ownerRole = session.user?.role;
    CancelGroup? selected;
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (sheet) => SafeArea(
        child: SingleChildScrollView(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  'Đơn đã hủy: ${stats.cancelledCount} · ${range.label}',
                  style: meowSectionStyle,
                ),
                const SizedBox(height: 2),
                const Text(
                  'Theo bộ lọc ngày, kênh và nhân viên đang chọn',
                  style: _noteStyle,
                ),
                const SizedBox(height: 8),
                for (final g in CancelGroup.values)
                  _link(
                    '${g.label}: ${stats.cancellations[g] ?? 0}${g == CancelGroup.abandoned ? ' (không tính vào đơn hủy)' : ''}',
                    () {
                      selected = g;
                      Navigator.pop(sheet);
                    },
                  ),
                if (stats.cancelReasons.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  const Text('Lý do phổ biến', style: meowLabelStyle),
                  const SizedBox(height: 4),
                ],
                for (final reason
                    in (stats.cancelReasons.entries.toList()
                          ..sort((a, b) => b.value.compareTo(a.value)))
                        .take(3))
                  Text(
                    '${reason.key}: ${reason.value}',
                    style: const TextStyle(fontSize: 13, height: 1.5),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
    if (selected != null &&
        source != null &&
        mounted &&
        sessionKey == _sessionKey) {
      await _open(
        '/order_history',
        arguments: OrderHistoryArgs(
          initialRange: range,
          ownerId: ownerId,
          ownerRole: ownerRole,
          snapshot: source,
          filter: OrderFilter(
            channel: channel,
            handlerId: handlerId,
            cancellation: selected,
          ),
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final session = context.watch<SessionProvider>();
    final all = _report?.orders ?? const <Order>[];
    final sellers = sellerChoices(all, _currentNames);
    if (_sellerId != null) {
      sellers.putIfAbsent(
        _sellerId!,
        () => _currentNames[_sellerId] ?? _sellerName,
      );
    }
    final filter = OrderFilter(
      channel: _channel,
      handlerId: session.isAdmin ? _sellerId : null,
    );
    final scoped = all
        .where((o) => filter.matches(o, defaultList: false))
        .toList();
    final orders = all.where((o) => filter.matches(o)).toList();
    final stats = RevenueStats.from(scoped);
    final refundOrders = _refunds?.orders ?? const <Order>[];
    final refundTotal = refundOrders
        .where((o) => o.hasValidRefund)
        .fold<int>(0, (s, o) => s + (o.refund?.amount ?? 0));
    final badRefunds = session.isAdmin
        ? refundOrders.where((o) => !o.hasValidRefund).toList()
        : const <Order>[];
    final reportChecks = _report == null ? const <Order>[] : stats.checkOrders;
    final checkIds = {
      for (final o in reportChecks) o.id,
      for (final o in badRefunds) o.id,
    };
    final reportMetrics = affectedMetrics(reportChecks);
    final online = _channel != OrderChannel.inStore;
    return Scaffold(
      appBar: MeowHeader(
        title: session.isAdmin ? 'Thống kê doanh thu' : 'Doanh thu của tôi',
      ),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
          children: [
            if (session.isAdmin) ...[
              if (_refundLoading) const LinearProgressIndicator(),
              if (_refundError != null) ...[
                MeowNotice(
                  '$_refundError${_refunds != null ? ' — đang giữ dữ liệu cũ' : ''}',
                ),
                const SizedBox(height: 12),
              ],
              if (refundOrders.isNotEmpty) ...[
                MeowSection(
                  title: 'Chờ hoàn tiền toàn quán',
                  subtitle:
                      'Không theo bộ lọc bên dưới · cập nhật lúc ${formatDateTime(_refunds!.loadedAt)}',
                  children: [
                    _link(
                      '${refundOrders.length} đơn chờ hoàn · ${formatMoney(refundTotal)}${badRefunds.isEmpty ? '' : ' (chưa đầy đủ)'}',
                      () => _open('/refunds'),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
              ],
            ],
            MeowCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  DateRangeBar(
                    value: _range,
                    maxDays: 92,
                    onChanged: (r) {
                      setState(() {
                        _range = r;
                        _report = null;
                      });
                      _loadOrders();
                    },
                  ),
                  if (session.isAdmin) ...[
                    const SizedBox(height: 12),
                    SegmentedButton<OrderChannel?>(
                      showSelectedIcon: false,
                      segments: const [
                        ButtonSegment(value: null, label: Text('Tất cả')),
                        ButtonSegment(
                          value: OrderChannel.inStore,
                          label: Text('Tại quán'),
                        ),
                        ButtonSegment(
                          value: OrderChannel.online,
                          label: Text('Online'),
                        ),
                      ],
                      selected: {_channel},
                      onSelectionChanged: (s) =>
                          setState(() => _channel = s.first),
                    ),
                    if (sellers.isNotEmpty) ...[
                      const SizedBox(height: 12),
                      const Text('Nhân viên phụ trách', style: meowLabelStyle),
                      const SizedBox(height: 8),
                      DropdownButtonFormField<String?>(
                        key: ValueKey('${session.uid}|$_sellerId'),
                        initialValue: _sellerId,
                        isExpanded: true,
                        style: const TextStyle(
                          fontFamily: AppTheme.fontFamily,
                          fontSize: 14,
                          fontWeight: FontWeight.w500,
                          color: AppColors.ink,
                        ),
                        items: [
                          const DropdownMenuItem(
                            value: null,
                            child: Text('Tất cả'),
                          ),
                          for (final e in sellers.entries)
                            DropdownMenuItem(
                              value: e.key,
                              child: Text(e.value.isEmpty ? e.key : e.value),
                            ),
                        ],
                        onChanged: (v) => setState(() {
                          _sellerId = v;
                          _sellerName = sellers[v] ?? '';
                        }),
                      ),
                    ],
                  ],
                  const SizedBox(height: 10),
                  Text(
                    [
                      'Tính theo ngày đặt đơn',
                      if (_report != null)
                        'cập nhật lúc ${formatDateTime(_report!.loadedAt)}',
                      'kéo xuống để làm mới',
                    ].join(' · '),
                    style: _noteStyle,
                  ),
                  if (session.isSeller && !session.isAdmin)
                    const Text(
                      'Đơn online được tính khi xác nhận bằng bản cập nhật mới; lịch sử cũ có thể chưa đầy đủ.',
                      style: _noteStyle,
                    ),
                ],
              ),
            ),
            if (_loading)
              const Padding(
                padding: EdgeInsets.all(12),
                child: LinearProgressIndicator(),
              ),
            if (_error != null) ...[
              const SizedBox(height: 12),
              MeowNotice(
                '$_error${_report != null ? ' — đang giữ dữ liệu cũ' : ''}',
              ),
            ],
            if (checkIds.isNotEmpty)
              _panel('Dữ liệu cần kiểm tra · ${checkIds.length} đơn', [
                if (reportChecks.isNotEmpty) ...[
                  Text(
                    'Theo kỳ/bộ lọc (${reportChecks.length} đơn · báo cáo lúc ${formatDateTime(_report!.loadedAt)})',
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                  if (reportMetrics.isNotEmpty)
                    Text(
                      'Chỉ số có thể chưa đầy đủ: ${reportMetrics.join(', ')}. Dữ liệu thiếu/sai không được tự coi là 0 hoặc đã thanh toán.',
                    ),
                  if (stats.unallocated > 0)
                    Text(
                      'Doanh thu chưa phân bổ phương thức: ${formatMoney(stats.unallocated)}',
                    ),
                  _link(
                    'Xem đơn cần kiểm tra trong kỳ',
                    () => _history(needsCheck: true),
                  ),
                ],
                if (badRefunds.isNotEmpty) ...[
                  if (reportChecks.isNotEmpty) const Divider(),
                  Text(
                    'Chờ hoàn toàn quán — không theo bộ lọc (${badRefunds.length} đơn · cập nhật lúc ${formatDateTime(_refunds!.loadedAt)})',
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                  const Text(
                    'Tổng tiền chờ hoàn toàn quán chưa đầy đủ do dữ liệu khoản hoàn tiền không hợp lệ.',
                  ),
                  for (final o in badRefunds)
                    Text(
                      '• ${o.orderCode.isEmpty ? o.id : o.orderCode}: Khoản hoàn tiền',
                    ),
                  _link(
                    'Mở danh sách hoàn tiền toàn quán',
                    () => _open('/refunds'),
                  ),
                ],
              ]),
            if (_report != null) ...[
              const SizedBox(height: 12),
              _RevenueCard(stats: stats),
              if (session.isAdmin && (stats.shipping > 0 || stats.extra > 0))
                _panel('Thành phần doanh thu', [
                  Text(
                    'Tiền món ${formatMoney(stats.food)} · Ship ${formatMoney(stats.shipping)} · Phát sinh ${formatMoney(stats.extra)}',
                  ),
                ]),
              if (session.isAdmin && online && stats.progressCount > 0)
                Padding(
                  padding: const EdgeInsets.only(top: 12),
                  child: MeowCard(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 16,
                      vertical: 6,
                    ),
                    child: _link(
                      'Đang xử lý: ${stats.progressCount} đơn · ${formatMoney(stats.progressTotal)} (chưa tính vào doanh thu)',
                      () => _history(progress: true),
                    ),
                  ),
                ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: _MiniStat(
                      label: 'Đơn hoàn tất',
                      value: '${stats.completedCount}',
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: _MiniStat(
                      label: 'TB / đơn',
                      value: formatMoney(stats.averageOrder),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: InkWell(
                      onTap: session.isAdmin
                          ? () => _showCancellations(stats)
                          : null,
                      child: _MiniStat(
                        label: 'Đơn đã hủy',
                        value: '${stats.cancelledCount}',
                        danger: stats.cancelledCount > 0,
                      ),
                    ),
                  ),
                ],
              ),
              if (session.isAdmin && online && stats.incidentCount > 0)
                _panel('Giao hàng có sự cố · ${stats.incidentCount} đơn', [
                  for (final g in IncidentGroup.values)
                    if ((stats.incidents[g] ?? 0) > 0)
                      _link(
                        '${g.label}: ${stats.incidents[g]}',
                        () => _history(incident: g),
                      ),
                  if (stats.recoveredFees > 0)
                    Text(
                      'Phí giao lại thành công: ${formatMoney(stats.recoveredFees)}',
                    ),
                  if (stats.retained > 0)
                    Text(
                      'Giá trị giữ lại theo đơn: ${formatMoney(stats.retained)}',
                    ),
                  if (stats.lostCod > 0)
                    Text(
                      'Tiền mặt, không thu được (giá bán): ${formatMoney(stats.lostCod)}',
                    ),
                ]),
              const SizedBox(height: 12),
              _BreakdownCard(
                title: 'Doanh thu theo cách thanh toán',
                subtitle: 'Theo đơn hoàn tất, không phải tiền thực nhận',
                rows: {
                  for (final m in PaymentMethod.values)
                    m.label: stats.byMethod[m] ?? 0,
                },
                total: stats.revenue,
                footer: session.isAdmin && online && stats.codUnsettled > 0
                    ? _link(
                        'Trong đó COD chưa nộp (đơn trong kỳ): ${formatMoney(stats.codUnsettled)} · Mở đối soát toàn quán',
                        () => _open('/cod_settlement'),
                      )
                    : null,
              ),
              const SizedBox(height: 12),
              _BreakdownCard(
                title: 'Doanh thu theo loại đơn',
                rows: {
                  Fulfillment.dineIn.label:
                      stats.byFulfillment[Fulfillment.dineIn] ?? 0,
                  Fulfillment.takeaway.label:
                      stats.byFulfillment[Fulfillment.takeaway] ?? 0,
                  if (session.isSeller)
                    'Giao hàng (online)':
                        stats.byFulfillment[Fulfillment.delivery] ?? 0,
                },
                total: stats.revenue,
              ),
              if (session.isAdmin && stats.staff.isNotEmpty)
                _panel('Đơn hoàn tất theo nhân viên', [
                  for (final row in stats.staff)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 6),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  row.id.isEmpty
                                      ? 'Cần kiểm tra'
                                      : _currentNames[row.id] ??
                                            (row.name.isEmpty
                                                ? row.id
                                                : row.name),
                                  style: const TextStyle(
                                    fontSize: 14,
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                                Text(
                                  '${row.inStore} tại quán + ${row.online} online',
                                  style: _noteStyle,
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(width: 10),
                          Text(
                            formatMoney(row.revenue),
                            style: const TextStyle(
                              fontSize: 14,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ],
                      ),
                    ),
                ]),
              const SizedBox(height: 12),
              _TopProductsCard(top: stats.topProducts),
              const SizedBox(height: 18),
              const Text('Đơn hàng', style: meowSectionStyle),
              const SizedBox(height: 10),
              if (orders.isEmpty)
                const MeowCard(
                  child: Text(
                    'Không có đơn trong khoảng thời gian này',
                    textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 14, color: AppColors.muted),
                  ),
                ),
              for (final o in orders) ...[
                OrderListTile(
                  order: o,
                  showSeller: session.isAdmin,
                  currentNames: _currentNames,
                  onReturn: _reload,
                ),
                const SizedBox(height: 10),
              ],
            ],
          ],
        ),
      ),
    );
  }
}

class _RevenueCard extends StatelessWidget {
  final RevenueStats stats;

  const _RevenueCard({required this.stats});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        gradient: AppColors.brandGradient,
        borderRadius: BorderRadius.circular(16),
        boxShadow: AppColors.buttonShadow,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Doanh thu',
            style: TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.w600,
              color: Color(0xFFFFF3E3),
            ),
          ),
          const SizedBox(height: 2),
          Text(
            formatMoney(stats.revenue),
            style: const TextStyle(
              fontSize: 24,
              fontWeight: FontWeight.w800,
              color: Colors.white,
            ),
          ),
          Text(
            'Không tính ${stats.cancelledCount} đơn đã hủy',
            style: const TextStyle(fontSize: 13, color: Color(0xFFFFF3E3)),
          ),
        ],
      ),
    );
  }
}

class _MiniStat extends StatelessWidget {
  final String label;
  final String value;
  final bool danger;

  const _MiniStat({
    required this.label,
    required this.value,
    this.danger = false,
  });

  @override
  Widget build(BuildContext context) {
    return MeowCard(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: const TextStyle(fontSize: 12, color: AppColors.muted),
          ),
          const SizedBox(height: 4),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(
              value,
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.w800,
                color: danger ? AppColors.danger : AppColors.ink,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _BreakdownCard extends StatelessWidget {
  final String title;
  final String? subtitle;
  final Map<String, int> rows;
  final int total;
  final Widget? footer;

  const _BreakdownCard({
    required this.title,
    this.subtitle,
    required this.rows,
    required this.total,
    this.footer,
  });

  @override
  Widget build(BuildContext context) {
    return MeowSection(
      title: title,
      subtitle: subtitle,
      children: [
          for (final e in rows.entries) ...[
            Row(
              children: [
                Expanded(
                  child: Text(
                    e.key,
                    style: const TextStyle(
                      fontSize: 14,
                      color: AppColors.inkSlate,
                    ),
                  ),
                ),
                Text(
                  formatMoney(e.value),
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w700,
                    color: AppColors.ink,
                  ),
                ),
                SizedBox(
                  width: 48,
                  child: Text(
                    total == 0 ? '0%' : '${(e.value * 100 / total).round()}%',
                    textAlign: TextAlign.right,
                    style: const TextStyle(
                      fontSize: 12,
                      color: AppColors.muted,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 4),
            ClipRRect(
              borderRadius: BorderRadius.circular(999),
              child: LinearProgressIndicator(
                value: total == 0 ? 0 : e.value / total,
                minHeight: 6,
                backgroundColor: AppColors.soft,
                color: AppColors.brand,
              ),
            ),
            const SizedBox(height: 12),
          ],
          ?footer,
      ],
    );
  }
}

class _TopProductsCard extends StatelessWidget {
  final List<MapEntry<String, int>> top;

  const _TopProductsCard({required this.top});

  @override
  Widget build(BuildContext context) {
    return MeowSection(
      title: 'Món bán chạy',
      children: [
          if (top.isEmpty)
            const Text(
              'Chưa có dữ liệu',
              style: TextStyle(color: AppColors.muted),
            )
          else
            for (var i = 0; i < top.length; i++)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Row(
                  children: [
                    CircleAvatar(
                      radius: 12,
                      backgroundColor: AppColors.soft,
                      child: Text(
                        '${i + 1}',
                        style: const TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w800,
                          color: AppColors.brand,
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        top[i].key,
                        style: const TextStyle(fontSize: 14),
                      ),
                    ),
                    Text(
                      '${top[i].value} ly',
                      style: const TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ],
                ),
              ),
      ],
    );
  }
}
