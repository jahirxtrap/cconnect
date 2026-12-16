use gtk::cairo::{RectangleInt, Region};

use crate::browser::Area;

/// Takes the areas out of a region whose corner sits at the origin.
pub(crate) fn cut<'a>(region: &Region, areas: impl Iterator<Item = &'a Area>, origin: (f64, f64)) {
    for area in areas {
        let (left, top) = ((area.x - origin.0).floor(), (area.y - origin.1).floor());
        let (right, bottom) = ((area.x - origin.0 + area.width).ceil(), (area.y - origin.1 + area.height).ceil());
        let (width, height) = ((right - left) as i32, (bottom - top) as i32);
        let _ = region.subtract(&rounded(left as i32, top as i32, width, height, area.radius.round() as i32));
    }
}

/// A rounded rectangle made of whole pixel rows.
pub(crate) fn rounded(x: i32, y: i32, width: i32, height: i32, radius: i32) -> Region {
    let radius = radius.clamp(0, width.min(height) / 2);
    let region = Region::create_rectangle(&RectangleInt::new(x, y + radius, width, height - radius * 2));
    for row in 0..radius {
        let rise = f64::from(radius - row) - 0.5;
        let reach = f64::from(radius).mul_add(f64::from(radius), -(rise * rise)).sqrt();
        let inset = radius - reach.round() as i32;
        for line in [y + row, y + height - 1 - row] {
            let _ = region.union_rectangle(&RectangleInt::new(x + inset, line, width - inset * 2, 1));
        }
    }
    region
}
