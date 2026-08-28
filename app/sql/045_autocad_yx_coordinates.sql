-- AutoCAD coordinate listings use the order Y, X.  Earlier versions of the
-- application presented/imported the first value as X, so exchange the
-- semantic X/Y values once for all existing spatial data.

UPDATE wells
SET coord_x = coord_y,
    coord_y = coord_x
WHERE coord_x IS NOT NULL OR coord_y IS NOT NULL;

-- Block outlines are GeoJSON internally ([X, Y]), so swap each stored point
-- while retaining the standard GeoJSON order after the semantic correction.
WITH point_rows AS (
    SELECT b.id,
           CAST(ring.key AS INTEGER) AS ring_no,
           CAST(point.key AS INTEGER) AS point_no,
           CASE
               WHEN json_array_length(point.value) > 2 THEN
                   json_insert(
                       json_array(
                           json_extract(point.value, '$[1]'),
                           json_extract(point.value, '$[0]')
                       ),
                       '$[#]', json_extract(point.value, '$[2]')
                   )
               ELSE
                   json_array(
                       json_extract(point.value, '$[1]'),
                       json_extract(point.value, '$[0]')
                   )
           END AS point_json
    FROM blocks AS b,
         json_each(b.shape_geojson, '$.coordinates') AS ring,
         json_each(ring.value) AS point
    WHERE json_valid(b.shape_geojson)
      AND json_extract(b.shape_geojson, '$.type') = 'Polygon'
), ring_rows AS (
    SELECT id,
           ring_no,
           json_group_array(json(point_json)) OVER (
               PARTITION BY id, ring_no
               ORDER BY point_no
               ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
           ) AS ring_json
    FROM point_rows
), polygon_rows AS (
    SELECT id,
           json_group_array(json(ring_json)) OVER (
               PARTITION BY id
               ORDER BY ring_no
               ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
           ) AS coordinates_json
    FROM (SELECT DISTINCT id, ring_no, ring_json FROM ring_rows)
)
UPDATE blocks
SET shape_geojson = json_set(
        shape_geojson,
        '$.coordinates',
        json((
            SELECT coordinates_json
            FROM polygon_rows
            WHERE polygon_rows.id = blocks.id
            LIMIT 1
        ))
    )
WHERE id IN (SELECT id FROM polygon_rows);

-- Map annotations use a flat list of points and must follow the same axes as
-- wells and block outlines.
WITH point_rows AS (
    SELECT a.id,
           CAST(point.key AS INTEGER) AS point_no,
           json_array(
               json_extract(point.value, '$[1]'),
               json_extract(point.value, '$[0]')
           ) AS point_json
    FROM map_annotations AS a,
         json_each(a.geometry_json, '$.coordinates') AS point
    WHERE json_valid(a.geometry_json)
), annotation_rows AS (
    SELECT id,
           json_group_array(json(point_json)) OVER (
               PARTITION BY id
               ORDER BY point_no
               ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
           ) AS coordinates_json
    FROM point_rows
)
UPDATE map_annotations
SET geometry_json = json_set(
        geometry_json,
        '$.coordinates',
        json((
            SELECT coordinates_json
            FROM annotation_rows
            WHERE annotation_rows.id = map_annotations.id
            LIMIT 1
        ))
    )
WHERE id IN (SELECT id FROM annotation_rows);

INSERT OR REPLACE INTO app_meta(key, value)
VALUES ('schema_version', '045_autocad_yx_coordinates');
