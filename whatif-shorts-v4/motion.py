"""Reusable motion math for original V4 scenes. No scene, assets or render on import."""
from bisect import bisect_right
from itertools import accumulate
from math import asinh, degrees, dist, isfinite, radians, tan


def ease(value):
    """Smooth start and stop for a camera or mechanical move."""
    x = max(0., min(1., value))
    return x*x*x*(10 + x*(-15 + 6*x))


def route_xy(points, bounds, rectangle=(70, 235, 915, 1240)):
    """Web Mercator, longitude then latitude. Match a licensed basemap with the same bounds."""
    west, south, east, north = bounds
    left, top, right, bottom = rectangle
    if not (-180 <= west < east <= 180 and -85 <= south < north <= 85 and left < right and top < bottom):
        raise ValueError("Split dateline crossings and check the map frame")
    def project(lat):
        return degrees(asinh(tan(radians(lat))))
    height = project(north) - project(south)
    scale = min((right-left)/(east-west), (bottom-top)/height)
    x0 = (left+right - (east-west)*scale)/2
    y0 = (top+bottom - height*scale)/2
    result = []
    for lon, lat in points:
        if not (west <= lon <= east and south <= lat <= north):
            raise ValueError("Point outside verified bounds")
        result.append((x0 + scale*(lon-west), y0 + scale*(project(north)-project(lat))))
    return result


def follow(points, progress):
    """Return a partially drawn path. Screen length represents animation time only."""
    if len(points) < 2 or not 0 <= progress <= 1:
        raise ValueError("Check waypoints and progress")
    lengths = [dist(a, b) for a, b in zip(points, points[1:])]
    if not all(isfinite(x) and x > 0 for x in lengths):
        raise ValueError("Degenerate route")
    totals = list(accumulate(lengths))
    if progress == 1:
        return list(points)
    d = progress * totals[-1]
    i = bisect_right(totals, d)
    local = 1 - (totals[i]-d)/lengths[i]
    tip = tuple(a + (b-a)*local for a, b in zip(points[i], points[i+1]))
    return list(points[:i+1]) + ([tip] if local > 0 else [])


def keyframe(obj, channel, start, stop, a, b):
    """Animate an existing Blender object with a smooth, bounded move. All coordinates local."""
    if channel not in {"location", "rotation_euler", "scale"} or stop <= start or len(a) != 3 or len(b) != 3:
        raise ValueError("Check transform and frame range")
    for frame in range(start, stop+1):
        u = ease((frame-start)/(stop-start))
        setattr(obj, channel, tuple(x+(y-x)*u for x, y in zip(a, b)))
        obj.keyframe_insert(data_path=channel, frame=frame)
