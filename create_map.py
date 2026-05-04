import streamlit as st
import folium
from folium import plugins
from folium.plugins import MousePosition
from folium.plugins import MarkerCluster
import geopandas as gpd
import json
import pandas as pd
import numpy as np
from shapely.geometry import Polygon, Point
from shapely import wkt
import tempfile
import base64
import traceback
from streamlit_folium import folium_static

st.set_page_config(page_title="Генератор карт", layout="wide")
st.title("🗺️ Конструктор интерактивных карт из GeoJSON")
st.markdown("Загрузите файлы с полигонами и точками, настройте цвета и скачайте HTML‑карту.")


import json
import geopandas as gpd
from shapely.geometry import shape as shapely_shape
import streamlit as st

def from_geojson_to_dataframe(file_bytes):
    try:
        data = json.loads(file_bytes)
    except Exception as e:
        st.error(f"Не удалось прочитать JSON: {e}")
        return gpd.GeoDataFrame()

    if data.get('type') == 'FeatureCollection':
        features = data.get('features', [])
    elif data.get('type') == 'Feature':
        features = [data]
    elif data.get('type') is not None: 
        features = [{
            'type': 'Feature',
            'geometry': data,
            'properties': {}
        }]
    else:
        st.error("Неизвестный формат GeoJSON (нет поля 'type').")
        return gpd.GeoDataFrame()

    rows = []
    for feat in features:
        props = feat.get('properties', {})
        geom = feat.get('geometry', None)

        if geom is None:
            continue

        name = None
        for key in ['name', 'Name', 'Назва', 'Ресто', 'Магаз', 'Точка', 'Номер', 'idBrand', 'merchant_i']:
            if key in props:
                name = props[key]
                break
        if name is None:
            name = '—'


        try:
            shape = shapely_shape(geom)
        except Exception:
            shape = None

        if shape is None or shape.is_empty:
            continue


        row_dict = {
            'name': name,
            'geometry': shape,
        }

        for k, v in props.items():
            if k not in row_dict:
                row_dict[k] = v
        rows.append(row_dict)

    if not rows:
        st.warning("Не найдено объектов с поддерживаемой геометрией.")
        return gpd.GeoDataFrame()

    gdf = gpd.GeoDataFrame(rows, geometry='geometry', crs='EPSG:4326')
    return gdf

# Функция построения карты
def build_map(polygon_layers, point_layers):
    """polygon_layers: список словарей {'gdf': GeoDataFrame, 'name': str, 'fill_color': .., 'stroke_color': .., 'opacity': ..}
       point_layers: список словарей {'gdf': GeoDataFrame, 'name': str, 'color': .., 'radius': ..}
    """
    bounds = []
    for layer in polygon_layers:
        bounds.extend(layer['gdf'].total_bounds)
    for layer in point_layers:
        bounds.extend(layer['gdf'].total_bounds)

    if bounds:
        minx, miny, maxx, maxy = min(bounds[::2]), min(bounds[1::2]), max(bounds[::2]), max(bounds[1::2])
        center = [(miny+maxy)/2, (minx+maxx)/2]
        m = folium.Map(location=center, zoom_start=11, tiles='cartodbpositron')
    else:
        m = folium.Map(location=[55.75, 37.6], zoom_start=7, tiles='cartodbpositron')


    for layer in polygon_layers:
        gdf = layer['gdf']
        name = layer['name']
        fill = layer['fill_color']
        stroke = layer['stroke_color']
        opacity = layer['opacity']


        style = {
            'fillColor': fill,
            'color': stroke,
            'fillOpacity': opacity,
            'weight': 1.5
        }

        tooltip = folium.GeoJsonTooltip(fields=['name'], aliases=[f'{name}: '])

        folium.GeoJson(
            gdf,
            style_function=lambda x, s=style: s,
            tooltip=tooltip,
            name=name
        ).add_to(m)

    for layer in point_layers:
        gdf = layer['gdf']
        name = layer['name']
        color = layer['color']
        radius = layer['radius']

        feature_group = folium.FeatureGroup(name=name)
        for _, row in gdf.iterrows():
            coords = (row.geometry.y, row.geometry.x)
            label = row.get('name', '')
            folium.CircleMarker(
                location=coords,
                radius=radius,
                popup=label,
                fill_color=color,
                color='black',
                weight=1,
                fill_opacity=0.9
            ).add_to(feature_group)
        feature_group.add_to(m)

    legend_items = []
    for layer in polygon_layers:
        legend_items.append(
            f'<i style="background:{layer["fill_color"]}; width:12px; height:12px; display:inline-block; '
            f'margin-right:6px; border:1px solid #444;"></i> {layer["name"]}<br>'
        )
    for layer in point_layers:
        legend_items.append(
            f'<i style="background:{layer["color"]}; width:10px; height:10px; border-radius:50%; '
            f'display:inline-block; margin-right:6px;"></i> {layer["name"]}<br>'
        )

    if legend_items:
        legend_html = f"""
        <div style="position: fixed; bottom: 30px; left: 30px; width: 240px;
                    background-color: white; border:2px solid grey; z-index:9999;
                    font-size:14px; border-radius:8px; padding: 10px;
                    box-shadow: 2px 2px 6px rgba(0,0,0,0.3);">
        <b>Легенда</b><br>
        {''.join(legend_items)}
        </div>
        """
        m.get_root().html.add_child(folium.Element(legend_html))

    MousePosition().add_to(m)
    folium.LayerControl().add_to(m)
    plugins.Fullscreen().add_to(m)

    return m


st.header("Слои с полигонами (зоны)")
polygon_files = st.file_uploader(
    "Загрузите GeoJSON с полигонами", type=['geojson', 'json'],
    accept_multiple_files=True, key='polygons'
)

polygon_layers_config = []
if polygon_files:
    for i, file in enumerate(polygon_files):
        with st.expander(f"Файл {i+1}: {file.name}", expanded=(i==0)):
            gdf = from_geojson_to_dataframe(file.read())
            if gdf.empty:
                st.warning("В файле не найдено полигонов.")
                continue
            col1, col2 = st.columns(2)
            name = col1.text_input("Название слоя", value=file.name.rsplit('.',1)[0], key=f"poly_name_{i}")
            fill = col2.color_picker("Цвет заливки", '#3186cc', key=f"poly_fill_{i}")
            stroke = col1.color_picker("Цвет обводки", '#000000', key=f"poly_stroke_{i}")
            opacity = col2.slider("Прозрачность", 0.0, 1.0, 0.4, 0.05, key=f"poly_op_{i}")
            polygon_layers_config.append({
                'gdf': gdf,
                'name': name,
                'fill_color': fill,
                'stroke_color': stroke,
                'opacity': opacity
            })

st.header("Слои с точками")
point_files = st.file_uploader(
    "Загрузите GeoJSON с точками", type=['geojson', 'json'],
    accept_multiple_files=True, key='points'
)

point_layers_config = []
if point_files:
    for j, file in enumerate(point_files):
        with st.expander(f"Файл {j+1}: {file.name}", expanded=(j==0)):
            gdf = from_geojson_to_dataframe(file.read())
            if gdf.empty:
                st.warning("Не найдено точек.")
                continue
            col1, col2 = st.columns(2)
            name = col1.text_input("Название слоя", value=file.name.rsplit('.',1)[0], key=f"point_name_{j}")
            color = col2.color_picker("Цвет маркеров", '#ff7800', key=f"point_color_{j}")
            radius = col1.slider("Радиус", 2, 12, 5, key=f"point_radius_{j}")
            point_layers_config.append({
                'gdf': gdf,
                'name': name,
                'color': color,
                'radius': radius
            })

if st.button("🔄 Построить карту", use_container_width=True):
    if not polygon_layers_config and not point_layers_config:
        st.error("Загрузите хотя бы один файл.")
    else:
        with st.spinner("Формируем карту..."):
            m = build_map(polygon_layers_config, point_layers_config)

        st.subheader("Предпросмотр")
        folium_static(m, width=1100, height=600)

        map_html = m.get_root().render()
        b64 = base64.b64encode(map_html.encode()).decode()
        href = f'<a href="data:text/html;base64,{b64}" download="map.html">📥 Скачать HTML-карту</a>'
        st.markdown(href, unsafe_allow_html=True)
