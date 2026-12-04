"""Read regional WGS84 linework and project its vertices into a shared tangent plane."""

import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET


_GPX = {"http://www.topografix.com/GPX/1/0", "http://www.topografix.com/GPX/1/1"}
_CRS84 = {"OGC:CRS84", "urn:ogc:def:crs:OGC:1.3:CRS84", "urn:ogc:def:crs:OGC::CRS84"}
_WGS84_A = 6378137.0
_F = 1 / 298.257223563
_E2 = _F * (2 - _F)
_MAX_CHORD = 2 * math.sin(math.radians(2) / 2)


def _position(lon, lat):
    if type(lon) not in (float, int) or type(lat) not in (float, int):
        raise ValueError("Longitude and latitude must be numbers")
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError("Longitude or latitude is outside the WGS84 coordinate range")
    return float(lon), float(lat)


def _gpx_parts(path):
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise ValueError("Invalid GPX XML") from exc
    namespace, _, name = root.tag.rpartition("}")
    if name != "gpx" or namespace.removeprefix("{") not in _GPX:
        raise ValueError("Expected a GPX 1.0 or 1.1 document")
    ns = namespace + "}"

    def points(parent, tag):
        try:
            return [_position(float(p.get("lon", "")), float(p.get("lat", "")))
                    for p in parent.findall(ns + tag)]
        except ValueError as exc:
            raise ValueError("Invalid longitude or latitude in GPX linework") from exc

    for child in root:
        if child.tag == ns + "rte":
            yield points(child, "rtept")
        elif child.tag == ns + "trk":
            for segment in child.findall(ns + "trkseg"):
                yield points(segment, "trkpt")


def _geojson_parts(obj, ignore_points):
    if not isinstance(obj, dict):
        raise ValueError("Expected a GeoJSON line geometry or feature")
    crs = obj.get("crs")
    if crs is not None:
        properties = crs.get("properties") if isinstance(crs, dict) else None
        if not (isinstance(properties, dict) and crs.get("type") == "name"
                and isinstance(properties.get("name"), str) and properties["name"] in _CRS84):
            raise ValueError("GeoJSON must use WGS84 longitude, latitude (CRS84)")
    kind = obj.get("type")
    if kind == "Feature":
        yield from _geojson_parts(obj.get("geometry"), ignore_points)
    elif kind in ("FeatureCollection", "GeometryCollection"):
        items = obj.get("features" if kind == "FeatureCollection" else "geometries")
        if not isinstance(items, list):
            raise ValueError("Expected a list of GeoJSON collection members")
        for item in items:
            yield from _geojson_parts(item, ignore_points)
    elif ignore_points and kind in ("Point", "MultiPoint"):
        return
    elif kind in ("LineString", "MultiLineString"):
        coordinates = obj.get("coordinates")
        lines = [coordinates] if kind == "LineString" else coordinates
        if not isinstance(lines, list):
            raise ValueError("Expected GeoJSON line coordinates")
        for line in lines:
            if not isinstance(line, list) or len(line) < 2:
                raise ValueError("A GeoJSON LineString needs at least two positions")
            if not all(isinstance(p, list) and len(p) >= 2 for p in line):
                raise ValueError("Each GeoJSON position needs longitude and latitude")
            yield [_position(p[0], p[1]) for p in line]
    else:
        raise ValueError("Only GeoJSON line geometries and collections of lines are supported")


def read_parts(path, *, ignore_points=False):
    """Read disconnected linework. Optionally skip GeoJSON waypoint geometries."""
    path = Path(path)
    if path.suffix.lower() == ".gpx":
        return list(_gpx_parts(path))
    if path.suffix.lower() in (".json", ".geojson"):
        parts = list(_geojson_parts(json.loads(path.read_bytes()), ignore_points))
        if ignore_points and not parts:
            raise ValueError("GeoJSON contains no linework to compare")
        return parts
    raise ValueError("Expected a .gpx, .geojson, or .json file")


def _normal(lon, lat):
    if abs(lat) == 90:
        return 0.0, 0.0, math.copysign(1, lat)
    if lon == 180:
        lon = -180
    lon, lat = math.radians(lon), math.radians(lat)
    return math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)


def _ecef(normal):
    x, y, z = normal
    n = _WGS84_A / math.sqrt(1 - _E2 * z * z)
    return n * x, n * y, n * (1 - _E2) * z


def project_pair(first, second):
    """Return metre-valued east/north coordinates on the WGS84 tangent plane.

    The bounding-box midpoint of the unit surface normals defines a common
    origin independent of point order and of duplicated vertices.
    """
    normals = {p: _normal(*p) for parts in (first, second) for part in parts for p in part}
    if not normals:
        raise ValueError("Inputs contain no route geometry")
    axes = zip(*normals.values())
    center = tuple((min(axis) + max(axis)) / 2 for axis in axes)
    magnitude = math.hypot(*center)
    if magnitude < 1e-12:
        raise ValueError("Routes exceed the regional projection extent")
    origin = tuple(value / magnitude for value in center)
    lon = math.atan2(origin[1], origin[0])
    east = -math.sin(lon), math.cos(lon), 0
    north = -origin[2] * math.cos(lon), -origin[2] * math.sin(lon), math.hypot(*origin[:2])
    x0, y0, z0 = _ecef(origin)
    result = {}
    for point, normal in normals.items():
        if math.dist(normal, origin) > _MAX_CHORD:
            raise ValueError("Regional coverage requires all vertices within 2 degrees of the shared origin")
        x, y, z = _ecef(normal)
        result[point] = ((x - x0) * east[0] + (y - y0) * east[1],
                         (x - x0) * north[0] + (y - y0) * north[1] + (z - z0) * north[2])
    return tuple([[result[p] for p in part] for part in parts] for parts in (first, second))
