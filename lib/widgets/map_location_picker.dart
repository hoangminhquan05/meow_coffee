import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:geolocator/geolocator.dart';
import 'package:latlong2/latlong.dart';

import '../services/place_search_service.dart';
import '../theme/app_theme.dart';
import 'meow_ui.dart';

/// Tâm bản đồ mặc định khi chưa có vị trí (Hồ Gươm, Hà Nội).
const _defaultCenter = LatLng(21.0285, 105.8542);

/// Lớp bản đồ OpenStreetMap dùng chung (miễn phí, không cần API key).
/// Dùng tên miền phụ `tile.osm.org` vì một số mạng tại VN không phân giải được
/// `tile.openstreetmap.org` (bản đồ hiện ô xám). Lỗi thì lấy từ máy chủ
/// OSM Đức. (CARTO đã yêu cầu API key nên không dùng.)
TileLayer osmTileLayer() => TileLayer(
      urlTemplate: 'https://tile.osm.org/{z}/{x}/{y}.png',
      fallbackUrl: 'https://tile.openstreetmap.de/{z}/{x}/{y}.png',
      maxZoom: 19,
      userAgentPackageName: 'vn.meowcoffee.dacn2',
    );

/// Ghi công nguồn bản đồ (bắt buộc theo điều khoản sử dụng của OSM).
const mapAttribution = RichAttributionWidget(
  attributions: [TextSourceAttribution('© OpenStreetMap contributors')],
);

/// Chỗ đã ghim: tọa độ + tên chỗ nếu khách chọn từ ô tìm kiếm (kéo bản đồ sau đó → null).
class PickedPlace {
  final LatLng point;
  final String? label;

  const PickedPlace(this.point, [this.label]);
}

/// Mở màn ghim vị trí; trả về toạ độ đã chọn hoặc null nếu hủy.
Future<LatLng?> pickLocationOnMap(
  BuildContext context, {
  LatLng? initial,
  String title = 'Ghim vị trí',
}) async =>
    (await pickPlaceOnMap(context, initial: initial, title: title))?.point;

/// Như [pickLocationOnMap], kèm tên chỗ nếu khách chọn từ ô tìm kiếm.
Future<PickedPlace?> pickPlaceOnMap(
  BuildContext context, {
  LatLng? initial,
  String title = 'Ghim vị trí',
  PlaceSearchService? search,
}) {
  return Navigator.push<PickedPlace>(
    context,
    MaterialPageRoute(
      builder: (_) => MapLocationPickerScreen(initial: initial, title: title, search: search),
    ),
  );
}

/// Kéo bản đồ để ghim nằm đúng vị trí; nút GPS đưa về vị trí hiện tại; ô tìm kiếm (Vietmap,
/// khi có VIETMAP_API_KEY) đưa ghim tới chỗ khách gõ.
class MapLocationPickerScreen extends StatefulWidget {
  final LatLng? initial;
  final String title;

  /// Tìm địa điểm; null = [PlaceSearchService.instance]. Chưa có khóa → ẩn ô tìm kiếm.
  final PlaceSearchService? search;

  const MapLocationPickerScreen({super.key, this.initial, required this.title, this.search});

  @override
  State<MapLocationPickerScreen> createState() =>
      _MapLocationPickerScreenState();
}

class _MapLocationPickerScreenState extends State<MapLocationPickerScreen> {
  final _mapController = MapController();
  late LatLng _center = widget.initial ?? _defaultCenter;
  bool _locating = false;

  late final PlaceSearchService _search = widget.search ?? PlaceSearchService.instance;
  final _query = TextEditingController();
  final _queryFocus = FocusNode();
  Timer? _debounce;
  int _searchSeq = 0; // bỏ kết quả của lần gõ cũ về muộn
  List<PlaceSuggestion> _results = const [];
  bool _searching = false;
  String? _searchError;

  /// Chỗ vừa chọn từ ô tìm kiếm; kéo bản đồ ra khỏi đó thì bỏ tên.
  PlaceResult? _chosen;

  @override
  void dispose() {
    _debounce?.cancel();
    _query.dispose();
    _queryFocus.dispose();
    super.dispose();
  }

  /// Chờ khách ngưng gõ 400 ms rồi mới tìm (mỗi lần tìm tính 1 lượt Vietmap).
  void _onQuery(String text) {
    _debounce?.cancel();
    final q = text.trim();
    if (q.length < 2) {
      _searchSeq++;
      setState(() {
        _results = const [];
        _searching = false;
        _searchError = null;
      });
      return;
    }
    _debounce = Timer(const Duration(milliseconds: 400), () => _runSearch(q));
  }

  Future<void> _runSearch(String q) async {
    final seq = ++_searchSeq;
    setState(() {
      _searching = true;
      _searchError = null;
    });
    try {
      final found = await _search.autocomplete(q, focus: _center);
      if (!mounted || seq != _searchSeq) return;
      setState(() {
        _results = found.take(6).toList();
        _searchError = found.isEmpty ? 'Không tìm thấy, bạn thử gõ khác nhé' : null;
      });
    } on PlaceSearchError catch (e) {
      if (!mounted || seq != _searchSeq) return;
      setState(() {
        _results = const [];
        _searchError = e.message;
      });
    } finally {
      if (mounted && seq == _searchSeq) setState(() => _searching = false);
    }
  }

  /// Bấm một gợi ý → lấy tọa độ → đưa ghim tới đó.
  Future<void> _choose(PlaceSuggestion s) async {
    final seq = ++_searchSeq;
    _debounce?.cancel();
    _queryFocus.unfocus();
    setState(() {
      _searching = true;
      _searchError = null;
    });
    try {
      final place = await _search.place(s);
      if (!mounted || seq != _searchSeq) return;
      _mapController.move(place.point, 17);
      setState(() {
        _center = place.point;
        _chosen = place;
        _results = const [];
        _query.text = s.label;
      });
    } on PlaceSearchError catch (e) {
      if (!mounted || seq != _searchSeq) return;
      setState(() => _searchError = e.message);
    } finally {
      if (mounted && seq == _searchSeq) setState(() => _searching = false);
    }
  }

  void _clearQuery() {
    _debounce?.cancel();
    _searchSeq++;
    _query.clear();
    setState(() {
      _results = const [];
      _searching = false;
      _searchError = null;
    });
  }

  /// Tâm bản đồ còn ở chỗ vừa chọn (sai lệch dưới ~10 m) → giữ tên chỗ.
  String? get _label {
    final c = _chosen;
    if (c == null) return null;
    return const Distance().as(LengthUnit.Meter, c.point, _center) < 10 ? c.label : null;
  }

  @override
  void initState() {
    super.initState();
    // Chưa có vị trí → thử lấy GPS ngay để đỡ phải kéo xa.
    if (widget.initial == null) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _goToMyLocation());
    }
  }

  Future<void> _goToMyLocation() async {
    setState(() => _locating = true);
    try {
      final pos = await getCurrentPosition();
      if (!mounted) return;
      final here = LatLng(pos.latitude, pos.longitude);
      _mapController.move(here, 17);
      setState(() {
        _center = here;
        _chosen = null;
      });
    } on LocationError catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.message)),
      );
    } finally {
      if (mounted) setState(() => _locating = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: MeowHeader(title: widget.title),
      // Bản đồ chiếm phần trên; thanh xác nhận nằm riêng bên dưới để không
      // che nút GPS và phần ghi công nguồn bản đồ.
      body: Column(
        children: [
          Expanded(
            child: Stack(
              children: [
                FlutterMap(
                  mapController: _mapController,
                  options: MapOptions(
                    initialCenter: _center,
                    initialZoom: widget.initial == null ? 13 : 17,
                    onPositionChanged: (camera, _) =>
                        setState(() => _center = camera.center),
                  ),
                  children: [
                    osmTileLayer(),
                    mapAttribution,
                  ],
                ),
                // Ghim cố định giữa bản đồ; mũi ghim chạm đúng tâm.
                const IgnorePointer(
                  child: Center(
                    child: Padding(
                      padding: EdgeInsets.only(bottom: 40),
                      child: Icon(Icons.location_on,
                          size: 44, color: AppColors.danger),
                    ),
                  ),
                ),
                Positioned(
                  right: 16,
                  top: _search.enabled ? 76 : 16,
                  child: FloatingActionButton.small(
                    heroTag: 'gps',
                    tooltip: 'Vị trí hiện tại',
                    backgroundColor: AppColors.surface,
                    onPressed: _locating ? null : _goToMyLocation,
                    child: _locating
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.my_location, color: AppColors.brand),
                  ),
                ),
                if (_search.enabled)
                  Positioned(
                    left: 12,
                    right: 12,
                    top: 12,
                    child: _SearchBox(
                      controller: _query,
                      focusNode: _queryFocus,
                      searching: _searching,
                      error: _searchError,
                      results: _results,
                      onChanged: _onQuery,
                      onClear: _clearQuery,
                      onChoose: _choose,
                    ),
                  ),
              ],
            ),
          ),
          Container(
            decoration: const BoxDecoration(
              color: AppColors.surface,
              border: Border(top: BorderSide(color: AppColors.borderSubtle)),
            ),
            child: SafeArea(
              top: false,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 10, 16, 14),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      _label != null
                          ? '📍 $_label'
                          : 'Kéo bản đồ để ghim nằm đúng vị trí · '
                              '${_center.latitude.toStringAsFixed(6)}, '
                              '${_center.longitude.toStringAsFixed(6)}',
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppColors.muted,
                      ),
                    ),
                    const SizedBox(height: 10),
                    MeowPrimaryButton(
                      label: 'Xác nhận vị trí này',
                      icon: Icons.check_rounded,
                      onPressed: () => Navigator.pop(context, PickedPlace(_center, _label)),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Ô tìm địa điểm nổi trên bản đồ + danh sách gợi ý ngay bên dưới.
class _SearchBox extends StatelessWidget {
  final TextEditingController controller;
  final FocusNode focusNode;
  final bool searching;
  final String? error;
  final List<PlaceSuggestion> results;
  final ValueChanged<String> onChanged;
  final VoidCallback onClear;
  final ValueChanged<PlaceSuggestion> onChoose;

  const _SearchBox({
    required this.controller,
    required this.focusNode,
    required this.searching,
    required this.error,
    required this.results,
    required this.onChanged,
    required this.onClear,
    required this.onChoose,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      elevation: 4,
      shadowColor: Colors.black26,
      color: AppColors.surface,
      borderRadius: BorderRadius.circular(14),
      clipBehavior: Clip.antiAlias,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          TextField(
            key: const Key('map-search'),
            controller: controller,
            focusNode: focusNode,
            onChanged: onChanged,
            textInputAction: TextInputAction.search,
            decoration: InputDecoration(
              hintText: 'Tìm địa chỉ, tên đường, địa điểm…',
              border: InputBorder.none,
              filled: false,
              contentPadding: const EdgeInsets.symmetric(vertical: 14),
              prefixIcon: const Icon(Icons.search_rounded, color: AppColors.muted),
              suffixIcon: searching
                  ? const Padding(
                      padding: EdgeInsets.all(14),
                      child: SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      ),
                    )
                  : ValueListenableBuilder<TextEditingValue>(
                      valueListenable: controller,
                      builder: (_, v, _) => v.text.isEmpty
                          ? const SizedBox.shrink()
                          : IconButton(
                              tooltip: 'Xóa',
                              icon: const Icon(Icons.close_rounded, color: AppColors.muted),
                              onPressed: onClear,
                            ),
                    ),
            ),
          ),
          if (error != null)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
              child: Text(error!, style: const TextStyle(fontSize: 13, color: AppColors.muted)),
            ),
          if (results.isNotEmpty) ...[
            const Divider(height: 1, color: AppColors.borderSubtle),
            ConstrainedBox(
              constraints: const BoxConstraints(maxHeight: 300),
              child: ListView.separated(
                shrinkWrap: true,
                padding: EdgeInsets.zero,
                itemCount: results.length,
                separatorBuilder: (_, _) =>
                    const Divider(height: 1, indent: 52, color: AppColors.borderSubtle),
                itemBuilder: (_, i) {
                  final r = results[i];
                  return ListTile(
                    dense: true,
                    leading: const Icon(Icons.place_outlined, color: AppColors.brand),
                    title: Text(r.name, maxLines: 1, overflow: TextOverflow.ellipsis),
                    subtitle: r.address.isEmpty
                        ? null
                        : Text(r.address, maxLines: 1, overflow: TextOverflow.ellipsis),
                    onTap: () => onChoose(r),
                  );
                },
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class LocationError implements Exception {
  final String message;
  const LocationError(this.message);
}

/// Lấy vị trí GPS hiện tại, xin quyền nếu cần. Lỗi → [LocationError] tiếng Việt.
Future<Position> getCurrentPosition() async {
  if (!await Geolocator.isLocationServiceEnabled()) {
    throw const LocationError('Vui lòng bật dịch vụ vị trí (GPS) trên máy');
  }
  var permission = await Geolocator.checkPermission();
  if (permission == LocationPermission.denied) {
    permission = await Geolocator.requestPermission();
  }
  if (permission == LocationPermission.denied) {
    throw const LocationError('Bạn chưa cho phép app dùng vị trí');
  }
  if (permission == LocationPermission.deniedForever) {
    throw const LocationError(
      'Quyền vị trí đã bị chặn, hãy mở Cài đặt máy để cho phép',
    );
  }
  return Geolocator.getCurrentPosition(
    locationSettings: const LocationSettings(accuracy: LocationAccuracy.high),
  );
}

/// Bản đồ nhỏ hiển thị ghim tại vị trí cho trước.
/// Mặc định ở chế độ tĩnh (`interactive: false`, không kéo/thu phóng).
/// Khi bật `interactive: true`, người dùng có thể kéo và thu phóng để xem mà
/// không làm thay đổi hay lưu lại vị trí.
class MapPreview extends StatelessWidget {
  final LatLng location;
  final double height;
  final bool interactive;

  const MapPreview({
    super.key,
    required this.location,
    this.height = 160,
    this.interactive = false,
  });

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(16),
      child: SizedBox(
        height: height,
        child: FlutterMap(
          key: interactive ? null : ValueKey(location),
          options: MapOptions(
            initialCenter: location,
            initialZoom: 16,
            interactionOptions: InteractionOptions(
              flags: interactive ? InteractiveFlag.all : InteractiveFlag.none,
            ),
          ),
          children: [
            osmTileLayer(),
            MarkerLayer(
              markers: [
                Marker(
                  point: location,
                  width: 40,
                  height: 40,
                  alignment: Alignment.topCenter,
                  child: const Icon(
                    Icons.location_on,
                    size: 40,
                    color: AppColors.danger,
                  ),
                ),
              ],
            ),
            const SimpleAttributionWidget(
              source: Text('© OpenStreetMap',
                  style: TextStyle(fontSize: 10)),
            ),
          ],
        ),
      ),
    );
  }
}
