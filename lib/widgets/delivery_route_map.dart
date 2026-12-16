import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';

import '../services/route_service.dart';
import '../theme/app_theme.dart';
import 'map_location_picker.dart' show mapAttribution, osmTileLayer;
import 'meow_ui.dart' show MeowHeader;

/// Bản đồ đơn của shipper: ghim quán, shipper, khách và đường đi xe máy.
///
/// - Chưa lấy hàng ([viaShop]): shipper → quán → khách.
/// - Đã lấy hàng: shipper → khách.
/// - Chưa có vị trí shipper (chưa vào ca / chưa gửi GPS): đi từ quán.
/// Đường lấy từ [RouteService] (Valhalla, xe tay ga). Không lấy được → nối
/// thẳng bằng nét đứt và ghi rõ là đường thẳng. Nút góc phải mở bản đồ toàn
/// màn hình.
class DeliveryRouteMap extends StatefulWidget {
  final LatLng customer;
  final LatLng? shop;
  final LatLng? shipper;
  final bool viaShop;

  /// false = chỉ hiện ghim (đơn đã xong / không còn do mình giao).
  final bool showRoute;
  final double height;
  final RouteService? routes;

  const DeliveryRouteMap({
    super.key,
    required this.customer,
    this.shop,
    this.shipper,
    this.viaShop = false,
    this.showRoute = true,
    this.height = 220,
    this.routes,
  });

  /// Các điểm đường đi phải qua, theo thứ tự.
  static List<LatLng> stopsFor({
    required LatLng customer,
    LatLng? shop,
    LatLng? shipper,
    required bool viaShop,
  }) {
    return [
      ?shipper,
      if (shop != null && (viaShop || shipper == null)) shop,
      customer,
    ];
  }

  @override
  State<DeliveryRouteMap> createState() => _DeliveryRouteMapState();
}

class _DeliveryRouteMapState extends State<DeliveryRouteMap> {
  final _controller = MapController();
  bool _ready = false;
  DeliveryRoute? _route;
  bool _loading = false;
  bool _failed = false;
  String _key = '';

  RouteService get _routes => widget.routes ?? RouteService.instance;

  List<LatLng> get _stops => DeliveryRouteMap.stopsFor(
        customer: widget.customer,
        shop: widget.shop,
        shipper: widget.shipper,
        viaShop: widget.viaShop,
      );

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(DeliveryRouteMap old) {
    super.didUpdateWidget(old);
    _load();
  }

  /// Tìm lại đường khi các điểm đổi quá khoảng 100 m (shipper di chuyển, vừa lấy hàng…).
  void _load() {
    final stops = _stops;
    final key = widget.showRoute ? RouteService.keyOf(stops) : '';
    if (key == _key) return;
    _key = key;
    if (!widget.showRoute || stops.length < 2) {
      _route = null;
      _loading = _failed = false;
      return;
    }
    final hit = _routes.cached(stops);
    if (hit != null) {
      _route = hit;
      _loading = _failed = false;
      _fit();
      return;
    }
    _loading = true;
    _failed = false;
    _routes.route(stops).then((r) {
      if (!mounted || key != _key) return;
      setState(() {
        _route = r;
        _loading = false;
        _failed = r == null;
      });
      _fit();
    });
  }

  void _fit() {
    if (!_ready) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && _ready) _controller.fitCamera(_cameraFit(_allPoints()));
    });
  }

  List<LatLng> _allPoints() => [
        ..._stops,
        if (widget.shop != null) widget.shop!,
        ...?_route?.points,
      ];

  void _openFull() {
    Navigator.of(context).push(MaterialPageRoute<void>(
      builder: (_) => _FullRouteMap(
        stops: _stops,
        customer: widget.customer,
        shop: widget.shop,
        shipper: widget.shipper,
        route: _route,
        straight: widget.showRoute && _route == null,
        caption: _caption(),
      ),
    ));
  }

  String? _caption() {
    if (!widget.showRoute || _stops.length < 2) return null;
    if (_loading) return 'Đang tìm đường xe máy…';
    if (_route != null) return '${_route!.summary} (xe máy)';
    if (_failed) return 'Chưa lấy được đường đi, đang nối thẳng';
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final caption = _caption();
    return ClipRRect(
      borderRadius: BorderRadius.circular(16),
      child: SizedBox(
        height: widget.height,
        child: Stack(
          children: [
            _RouteMapView(
              controller: _controller,
              fit: _cameraFit(_allPoints()),
              customer: widget.customer,
              shop: widget.shop,
              shipper: widget.shipper,
              route: _route,
              straight: widget.showRoute && !_loading && _route == null ? _stops : null,
              onReady: () {
                _ready = true;
                _fit();
              },
            ),
            if (caption != null)
              Positioned(
                left: 8,
                top: 8,
                right: 56,
                child: _RouteCaption(text: caption, loading: _loading),
              ),
            Positioned(
              right: 8,
              top: 8,
              child: _MapButton(
                icon: Icons.open_in_full_rounded,
                tooltip: 'Phóng to bản đồ',
                onPressed: _openFull,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Bản đồ ở trang chính shipper (đang trong ca): vị trí của shipper và quán,
/// canh vừa cả hai. Shipper đi xa hơn khoảng 100 m thì canh lại.
class ShipperPositionMap extends StatefulWidget {
  final LatLng shipper;
  final LatLng? shop;
  final double height;

  const ShipperPositionMap({super.key, required this.shipper, this.shop, this.height = 180});

  @override
  State<ShipperPositionMap> createState() => _ShipperPositionMapState();
}

class _ShipperPositionMapState extends State<ShipperPositionMap> {
  final _controller = MapController();
  bool _ready = false;

  List<LatLng> get _points => [widget.shipper, ?widget.shop];

  CameraFit get _fit => _cameraFit(_points, maxZoom: 16, padding: const EdgeInsets.all(40));

  @override
  void didUpdateWidget(ShipperPositionMap old) {
    super.didUpdateWidget(old);
    if (_ready && RouteService.keyOf([old.shipper, ?old.shop]) != RouteService.keyOf(_points)) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _controller.fitCamera(_fit);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(16),
      child: SizedBox(
        height: widget.height,
        child: _RouteMapView(
          controller: _controller,
          fit: _fit,
          shop: widget.shop,
          shipper: widget.shipper,
          onReady: () => _ready = true,
        ),
      ),
    );
  }
}

CameraFit _cameraFit(List<LatLng> points,
        {double maxZoom = 17, EdgeInsets padding = const EdgeInsets.fromLTRB(36, 56, 36, 36)}) => CameraFit.coordinates(
      coordinates: points,
      padding: padding,
      maxZoom: maxZoom,
    );

/// Bản đồ (dùng chung cho ô nhỏ và màn toàn màn hình).
class _RouteMapView extends StatelessWidget {
  final MapController controller;
  final CameraFit fit;
  final LatLng? customer;
  final LatLng? shop;
  final LatLng? shipper;
  final DeliveryRoute? route;

  /// Không có đường thật: nối thẳng các điểm này bằng nét đứt.
  final List<LatLng>? straight;
  final VoidCallback? onReady;

  const _RouteMapView({
    required this.controller,
    required this.fit,
    this.customer,
    this.shop,
    this.shipper,
    this.route,
    this.straight,
    this.onReady,
  });

  @override
  Widget build(BuildContext context) {
    return FlutterMap(
      mapController: controller,
      options: MapOptions(
        initialCameraFit: fit,
        onMapReady: onReady,
        interactionOptions: const InteractionOptions(
          flags: InteractiveFlag.all & ~InteractiveFlag.rotate,
        ),
      ),
      children: [
        osmTileLayer(),
        if (route != null)
          PolylineLayer(polylines: [
            Polyline(
              points: route!.points,
              strokeWidth: 5,
              color: AppColors.brand,
              borderStrokeWidth: 2,
              borderColor: Colors.white,
            ),
          ])
        else if (straight != null && straight!.length >= 2)
          PolylineLayer(polylines: [
            Polyline(
              points: straight!,
              strokeWidth: 4,
              color: AppColors.brand.withValues(alpha: 0.7),
              pattern: StrokePattern.dashed(segments: const [12, 8]),
            ),
          ]),
        MarkerLayer(markers: [
          if (shop != null)
            Marker(
              point: shop!,
              width: 36,
              height: 36,
              child: const _Dot(
                icon: Icons.storefront_rounded,
                color: AppColors.brandDark,
                semantics: 'Quán',
              ),
            ),
          if (customer != null)
            Marker(
              point: customer!,
              width: 40,
              height: 40,
              alignment: Alignment.topCenter,
              child: const Icon(Icons.location_on, size: 40, color: AppColors.danger, semanticLabel: 'Khách'),
            ),
          if (shipper != null)
            Marker(
              point: shipper!,
              width: 36,
              height: 36,
              child: const _Dot(
                icon: Icons.two_wheeler_rounded,
                color: AppColors.success,
                semantics: 'Bạn đang ở đây',
              ),
            ),
        ]),
        mapAttribution,
      ],
    );
  }
}

class _Dot extends StatelessWidget {
  final IconData icon;
  final Color color;
  final String semantics;

  const _Dot({required this.icon, required this.color, required this.semantics});

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: semantics,
      child: Container(
        decoration: BoxDecoration(
          color: color,
          shape: BoxShape.circle,
          border: Border.all(color: Colors.white, width: 2),
          boxShadow: const [BoxShadow(color: Colors.black26, blurRadius: 4)],
        ),
        child: Icon(icon, size: 18, color: Colors.white),
      ),
    );
  }
}

class _RouteCaption extends StatelessWidget {
  final String text;
  final bool loading;

  const _RouteCaption({required this.text, required this.loading});

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: Alignment.centerLeft,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        decoration: BoxDecoration(
          color: Colors.white.withValues(alpha: 0.94),
          borderRadius: BorderRadius.circular(12),
          boxShadow: const [BoxShadow(color: Colors.black12, blurRadius: 4)],
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (loading) ...[
              const SizedBox(
                width: 12,
                height: 12,
                child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.brand),
              ),
              const SizedBox(width: 6),
            ] else ...[
              const Icon(Icons.route_rounded, size: 16, color: AppColors.brand),
              const SizedBox(width: 6),
            ],
            Flexible(
              child: Text(
                text,
                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppColors.ink),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _MapButton extends StatelessWidget {
  final IconData icon;
  final String tooltip;
  final VoidCallback onPressed;

  const _MapButton({required this.icon, required this.tooltip, required this.onPressed});

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.white,
      shape: const CircleBorder(),
      elevation: 2,
      child: IconButton(
        icon: Icon(icon, color: AppColors.brand),
        tooltip: tooltip,
        onPressed: onPressed,
      ),
    );
  }
}

/// Bản đồ toàn màn hình (nút "Phóng to bản đồ"): kéo, thu phóng tự do; nút về
/// lại toàn bộ đường đi.
class _FullRouteMap extends StatefulWidget {
  final List<LatLng> stops;
  final LatLng customer;
  final LatLng? shop;
  final LatLng? shipper;
  final DeliveryRoute? route;
  final bool straight;
  final String? caption;

  const _FullRouteMap({
    required this.stops,
    required this.customer,
    this.shop,
    this.shipper,
    this.route,
    required this.straight,
    this.caption,
  });

  @override
  State<_FullRouteMap> createState() => _FullRouteMapState();
}

class _FullRouteMapState extends State<_FullRouteMap> {
  final _controller = MapController();

  CameraFit get _fit => _cameraFit([
        ...widget.stops,
        if (widget.shop != null) widget.shop!,
        ...?widget.route?.points,
      ]);

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: const MeowHeader(title: 'Đường đi'),
      body: Stack(
        children: [
          _RouteMapView(
            controller: _controller,
            fit: _fit,
            customer: widget.customer,
            shop: widget.shop,
            shipper: widget.shipper,
            route: widget.route,
            straight: widget.straight ? widget.stops : null,
          ),
          if (widget.caption != null)
            Positioned(
              left: 12,
              top: 12,
              right: 72,
              child: _RouteCaption(text: widget.caption!, loading: false),
            ),
          Positioned(
            right: 12,
            top: 12,
            child: _MapButton(
              icon: Icons.center_focus_strong_rounded,
              tooltip: 'Xem toàn bộ đường đi',
              onPressed: () => _controller.fitCamera(_fit),
            ),
          ),
          const Positioned(left: 12, bottom: 28, child: _Legend()),
        ],
      ),
    );
  }
}

class _Legend extends StatelessWidget {
  const _Legend();

  @override
  Widget build(BuildContext context) {
    Widget row(Widget icon, String text) => Padding(
          padding: const EdgeInsets.symmetric(vertical: 2),
          child: Row(mainAxisSize: MainAxisSize.min, children: [
            SizedBox(width: 22, height: 22, child: icon),
            const SizedBox(width: 6),
            Text(text, style: const TextStyle(fontSize: 12, color: AppColors.ink)),
          ]),
        );
    return Container(
      padding: const EdgeInsets.all(8),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.94),
        borderRadius: BorderRadius.circular(12),
        boxShadow: const [BoxShadow(color: Colors.black12, blurRadius: 4)],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          row(const _Dot(icon: Icons.two_wheeler_rounded, color: AppColors.success, semantics: 'Bạn'), 'Bạn'),
          row(const _Dot(icon: Icons.storefront_rounded, color: AppColors.brandDark, semantics: 'Quán'), 'Quán'),
          row(const Icon(Icons.location_on, size: 22, color: AppColors.danger), 'Khách'),
        ],
      ),
    );
  }
}
