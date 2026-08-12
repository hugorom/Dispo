import dash
from dash import dcc, html, Input, Output, State, ALL
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
import numpy as np
import mysql.connector
from mysql.connector import Error
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')

# Configuración de la base de datos
config = {
    'user': 'disponibilidad',
    'password': 'd_2024',
    'host': '172.29.149.155',
    'port': 3306,
    'database': 'sihah'
}

# Función para conectar a la base de datos
def connect_to_db():
    try:
        connection = mysql.connector.connect(**config)
        if connection.is_connected():
            return connection
    except Error as e:
        print(f"Error al conectar a MySQL: {e}")
        return None

# Función para obtener lista de estados disponibles
def get_estados_disponibles():
    """Obtiene lista de estados con datos disponibles"""
    connection = connect_to_db()
    if connection:
        try:
            query = """
            SELECT DISTINCT e.estado
            FROM estaciones e
            WHERE e.estado IS NOT NULL 
                AND e.estado != ''
                AND EXISTS (
                    SELECT 1 FROM ddprecipitacio p 
                    WHERE p.Station = e.nombre
                )
            ORDER BY e.estado
            """
            df_estados = pd.read_sql(query, connection)
            connection.close()
            return df_estados['estado'].tolist()
        except Error as e:
            print(f"Error al obtener estados: {e}")
            connection.close()
            return []
    return []

# Función para obtener coordenadas del centro de un estado
def get_centro_estado(estado):
    """Obtiene el centro geográfico de un estado"""
    connection = connect_to_db()
    if connection:
        try:
            query = f"""
            SELECT 
                AVG(latitud) as lat_centro,
                AVG(longitud) as lon_centro,
                MIN(latitud) as lat_min,
                MAX(latitud) as lat_max,
                MIN(longitud) as lon_min,
                MAX(longitud) as lon_max
            FROM estaciones
            WHERE estado = '{estado}'
                AND latitud IS NOT NULL
                AND longitud IS NOT NULL
            """
            df_centro = pd.read_sql(query, connection)
            connection.close()
            
            if not df_centro.empty:
                centro = df_centro.iloc[0]
                # Calcular zoom basado en la extensión del estado
                lat_range = centro['lat_max'] - centro['lat_min']
                lon_range = centro['lon_max'] - centro['lon_min']
                max_range = max(lat_range, lon_range)
                
                # Ajustar zoom (menor número = más zoom)
                if max_range < 0.5:
                    zoom = 9
                elif max_range < 1:
                    zoom = 8
                elif max_range < 2:
                    zoom = 7
                else:
                    zoom = 6
                
                return {
                    'lat': centro['lat_centro'],
                    'lon': centro['lon_centro'],
                    'zoom': zoom
                }
        except Error as e:
            print(f"Error al obtener centro del estado: {e}")
            connection.close()
    
    # Valores por defecto para México
    centros_mexico = {
        'CDMX': {'lat': 19.4326, 'lon': -99.1332, 'zoom': 10},
        'Jalisco': {'lat': 20.6597, 'lon': -103.3496, 'zoom': 7},
        'Nuevo León': {'lat': 25.6866, 'lon': -100.3161, 'zoom': 8},
        'Quintana Roo': {'lat': 21.1619, 'lon': -86.8515, 'zoom': 8},
        'Veracruz': {'lat': 19.1738, 'lon': -96.1342, 'zoom': 7},
        'Puebla': {'lat': 19.0414, 'lon': -98.2063, 'zoom': 8},
        'Oaxaca': {'lat': 17.0732, 'lon': -96.7266, 'zoom': 7}
    }
    
    return centros_mexico.get(estado, {'lat': 23.6345, 'lon': -102.5528, 'zoom': 5})

# Función para obtener estaciones de un estado específico
def get_estaciones_por_estado(estado):
    """Obtiene estaciones de un estado específico"""
    connection = connect_to_db()
    if connection:
        try:
            query = f"""
            SELECT 
                id_estacion,
                nombre,
                latitud,
                longitud,
                estado,
                municipio
            FROM estaciones
            WHERE estado = '{estado}'
                AND latitud IS NOT NULL 
                AND longitud IS NOT NULL
                AND nombre IS NOT NULL
            ORDER BY nombre
            """
            df_estaciones = pd.read_sql(query, connection)
            connection.close()
            return df_estaciones
        except Error as e:
            print(f"Error al obtener estaciones por estado: {e}")
            connection.close()
            return pd.DataFrame()
    return pd.DataFrame()

# Función para obtener la última fecha con datos para un estado
def get_ultima_fecha_estado(estado):
    """Obtiene la última fecha con datos para un estado específico"""
    connection = connect_to_db()
    if connection:
        try:
            query = f"""
            SELECT MAX(p.Datee) as ultima_fecha
            FROM ddprecipitacio p
            INNER JOIN estaciones e ON p.Station = e.nombre
            WHERE e.estado = '{estado}'
                AND p.Valuee IS NOT NULL
            """
            df_fecha = pd.read_sql(query, connection)
            connection.close()
            
            if not df_fecha.empty and df_fecha['ultima_fecha'].iloc[0] is not None:
                return df_fecha['ultima_fecha'].iloc[0]
        except Error as e:
            print(f"Error al obtener última fecha: {e}")
            connection.close()
    
    # Si no hay datos, usar fecha de ayer
    return datetime.now() - timedelta(days=1)

# Función para formatear fecha a string
def formatear_fecha_sql(fecha):
    """Convierte fecha a formato string para SQL"""
    if isinstance(fecha, str):
        # Intentar diferentes formatos de fecha
        try:
            # Formato ISO: '2025-10-10T00:00:00'
            if 'T' in fecha:
                fecha_obj = datetime.fromisoformat(fecha.replace('Z', '+00:00'))
            # Formato simple: '2025-10-10'
            else:
                fecha_obj = datetime.strptime(fecha, '%Y-%m-%d')
        except:
            # Si falla, usar fecha actual
            fecha_obj = datetime.now()
    else:
        fecha_obj = fecha
    
    return fecha_obj.strftime('%Y-%m-%d')

# Función para obtener el primer día del año de una fecha
def get_primer_dia_año(fecha):
    """Obtiene el primer día del año de una fecha dada"""
    if isinstance(fecha, str):
        # Intentar diferentes formatos
        try:
            if 'T' in fecha:
                fecha_obj = datetime.fromisoformat(fecha.replace('Z', '+00:00'))
            else:
                fecha_obj = datetime.strptime(fecha, '%Y-%m-%d')
        except:
            fecha_obj = datetime.now()
    else:
        fecha_obj = fecha
    
    return datetime(fecha_obj.year, 1, 1)

# Función para obtener datos de precipitación por fecha y estado
def get_precipitacion_por_fecha_estado(fecha, estado):
    connection = connect_to_db()
    if connection:
        try:
            # Formatear fecha para SQL
            fecha_str = formatear_fecha_sql(fecha)
            
            query = f"""
            SELECT 
                p.Station as nombre,
                e.latitud,
                e.longitud,
                e.estado,
                e.municipio,
                e.id_estacion,
                p.Valuee as precipitacion,
                p.Datee as fecha
            FROM ddprecipitacio p
            INNER JOIN estaciones e ON p.Station = e.nombre
            WHERE p.Datee = '{fecha_str}'
                AND e.estado = '{estado}'
                AND p.Valuee IS NOT NULL
                AND e.latitud IS NOT NULL
                AND e.longitud IS NOT NULL
            ORDER BY p.Valuee DESC
            """
            df_precip = pd.read_sql(query, connection)
            connection.close()
            return df_precip
        except Error as e:
            print(f"Error al obtener precipitación por estado: {e}")
            connection.close()
            return pd.DataFrame()
    return pd.DataFrame()

# Función para verificar si hay datos para una fecha anterior/siguiente
def check_fecha_disponible(fecha, estado, direccion):
    """Verifica si hay datos para fecha anterior (-1) o siguiente (+1)"""
    connection = connect_to_db()
    if connection:
        try:
            # Formatear fecha
            fecha_str = formatear_fecha_sql(fecha)
            
            # Convertir a datetime
            if 'T' in fecha_str:
                fecha_obj = datetime.fromisoformat(fecha_str.replace('Z', '+00:00'))
            else:
                fecha_obj = datetime.strptime(fecha_str, '%Y-%m-%d')
            
            # Calcular fecha objetivo
            fecha_objetivo = fecha_obj + timedelta(days=direccion)
            fecha_objetivo_str = fecha_objetivo.strftime('%Y-%m-%d')
            
            query = f"""
            SELECT COUNT(*) as count
            FROM ddprecipitacio p
            INNER JOIN estaciones e ON p.Station = e.nombre
            WHERE p.Datee = '{fecha_objetivo_str}'
                AND e.estado = '{estado}'
                AND p.Valuee IS NOT NULL
            """
            df_count = pd.read_sql(query, connection)
            connection.close()
            
            return df_count['count'].iloc[0] > 0
        except Error as e:
            print(f"Error al verificar fecha disponible: {e}")
            connection.close()
            return False
    return False

# Función para obtener series temporales por estación
def get_serie_temporal(nombre_estacion, fecha_inicio, fecha_fin):
    connection = connect_to_db()
    if connection:
        try:
            # Formatear fechas
            fecha_inicio_str = formatear_fecha_sql(fecha_inicio)
            fecha_fin_str = formatear_fecha_sql(fecha_fin)
            
            query = f"""
            SELECT 
                p.Datee as fecha,
                p.Valuee as precipitacion
            FROM ddprecipitacio p
            WHERE p.Station = '{nombre_estacion}'
                AND p.Datee BETWEEN '{fecha_inicio_str}' AND '{fecha_fin_str}'
                AND p.Valuee IS NOT NULL
            ORDER BY p.Datee
            """
            df_serie = pd.read_sql(query, connection)
            connection.close()
            return df_serie
        except Error as e:
            print(f"Error al obtener serie temporal: {e}")
            connection.close()
            return pd.DataFrame()
    return pd.DataFrame()

# Función para obtener datos históricos para un estado
def get_datos_historicos_estado(fecha_inicio, fecha_fin, estado):
    connection = connect_to_db()
    if connection:
        try:
            # Formatear fechas
            fecha_inicio_str = formatear_fecha_sql(fecha_inicio)
            fecha_fin_str = formatear_fecha_sql(fecha_fin)
            
            query = f"""
            SELECT 
                p.Datee as fecha,
                p.Station as nombre,
                p.Valuee as precipitacion,
                e.latitud,
                e.longitud,
                e.estado,
                e.municipio
            FROM ddprecipitacio p
            INNER JOIN estaciones e ON p.Station = e.nombre
            WHERE p.Datee BETWEEN '{fecha_inicio_str}' AND '{fecha_fin_str}'
                AND e.estado = '{estado}'
                AND p.Valuee IS NOT NULL
                AND e.latitud IS NOT NULL
                AND e.longitud IS NOT NULL
            ORDER BY p.Datee
            LIMIT 5000
            """
            df_hist = pd.read_sql(query, connection)
            connection.close()
            return df_hist
        except Error as e:
            print(f"Error al obtener datos históricos: {e}")
            connection.close()
            return pd.DataFrame()
    return pd.DataFrame()

# Obtener datos iniciales mínimos
print("="*60)
print("Iniciando Dashboard Climatológico SIHAH - Por Pasos")
print("="*60)

# Obtener lista de estados (carga mínima inicial)
print("Cargando lista de estados disponibles...")
estados_disponibles = get_estados_disponibles()

print(f"Estados disponibles: {len(estados_disponibles)}")
print("="*60)

# Variables globales para almacenar datos del estado seleccionado
df_estaciones_estado = pd.DataFrame()
estado_seleccionado = None
ultima_fecha_estado = None

# Inicializar app Dash
app = dash.Dash(__name__, title="Dashboard Climatológico - SIHAH")
server = app.server
app.config.suppress_callback_exceptions = True

# Layout del dashboard por pasos
app.layout = html.Div([
    # Paso 1: Selección de estado (siempre visible)
    html.Div([
        html.H1("Dashboard Climatológico SIHAH", 
                style={'color': 'white', 'margin-bottom': '10px'}),
        html.P("Sistema Integrado de Hidrología y Alerta Temprana - Selecciona un estado para comenzar", 
               style={'color': 'rgba(255,255,255,0.8)', 'font-size': '14px'})
    ], style={'padding': '20px', 'background': 'linear-gradient(135deg, #1e3c72 0%, #2a5298 100%)', 
              'border-radius': '10px', 'color': 'white', 'text-align': 'center'}),
    
    # Filtro principal de estado
    html.Div([
        html.Div([
            html.Label("Seleccionar Estado:", 
                      style={'font-weight': 'bold', 'color': '#2c3e50', 'font-size': '16px'}),
            dcc.Dropdown(
                id='estado-selector',
                options=[{'label': estado, 'value': estado} for estado in estados_disponibles],
                placeholder='Selecciona un estado...',
                style={'width': '100%', 'margin-top': '10px'}
            ),
            html.Button('Cargar Dashboard del Estado', 
                       id='cargar-estado-btn',
                       n_clicks=0,
                       disabled=True,
                       style={'margin-top': '20px', 'width': '100%', 
                              'background': '#1e3c72', 'color': 'white',
                              'border': 'none', 'padding': '12px', 
                              'border-radius': '5px', 'cursor': 'pointer',
                              'font-weight': 'bold', 'font-size': '14px',
                              'transition': 'all 0.3s'})
        ], style={'background': 'white', 'padding': '30px', 'border-radius': '10px', 
                  'box-shadow': '0 4px 12px rgba(0,0,0,0.1)', 'max-width': '500px', 
                  'margin': '50px auto'})
    ], id='paso-1', style={'display': 'block'}),
    
    # Paso 2: Dashboard completo (oculto inicialmente)
    html.Div([
        # Notificación
        html.Div(id='notification', style={'margin': '10px 0'}),
        
        # Fila 1: Filtros y controles
        html.Div([
            # Selector de fecha con flechas
            html.Div([
                html.Label("Seleccionar fecha:", style={'font-weight': 'bold', 'color': '#2c3e50'}),
                html.Div([
                    html.Button('◀', 
                              id='prev-day-btn',
                              n_clicks=0,
                              style={'margin-right': '10px', 'background': '#1e3c72', 
                                     'color': 'white', 'border': 'none', 'padding': '8px 12px',
                                     'border-radius': '4px', 'cursor': 'pointer', 'font-weight': 'bold'}),
                    dcc.DatePickerSingle(
                        id='date-picker',
                        display_format='DD/MM/YYYY',
                        style={'flex': '1', 'margin-right': '10px'}
                    ),
                    html.Button('▶', 
                              id='next-day-btn',
                              n_clicks=0,
                              style={'background': '#1e3c72', 'color': 'white', 
                                     'border': 'none', 'padding': '8px 12px',
                                     'border-radius': '4px', 'cursor': 'pointer', 'font-weight': 'bold'}),
                ], style={'display': 'flex', 'align-items': 'center', 'margin-top': '5px'}),
                html.Button('Actualizar Datos', 
                           id='load-button',
                           n_clicks=0,
                           style={'margin-top': '10px', 'width': '100%', 
                                  'background': '#1e3c72', 'color': 'white',
                                  'border': 'none', 'padding': '10px', 
                                  'border-radius': '5px', 'cursor': 'pointer',
                                  'font-weight': 'bold', 'transition': 'all 0.3s'})
            ], style={'flex': '1', 'margin': '10px'}),
            
            # Selector de rango histórico
            html.Div([
                html.Label("Rango histórico para series:", style={'font-weight': 'bold', 'color': '#2c3e50'}),
                dcc.DatePickerRange(
                    id='hist-range',
                    display_format='DD/MM/YYYY',
                    style={'width': '100%', 'margin-top': '5px'}
                ),
                html.Div([
                    html.P("Rango por defecto: Primer día del año hasta fecha seleccionada",
                          style={'font-size': '12px', 'color': '#666', 'margin-top': '5px', 'font-style': 'italic'})
                ])
            ], style={'flex': '1', 'margin': '10px'}),
            
            # Información del estado seleccionado
            html.Div([
                html.Label("Estado seleccionado:", style={'font-weight': 'bold', 'color': '#2c3e50'}),
                html.Div([
                    html.H3(id='estado-nombre', 
                           style={'color': '#1e3c72', 'margin': '10px 0'}),
                    html.P(id='estado-info', 
                          style={'margin': '5px 0', 'font-size': '14px', 'color': '#666'}),
                    html.P(id='fecha-info',
                          style={'margin': '5px 0', 'font-size': '14px', 'color': '#1e3c72', 'font-weight': 'bold'}),
                    html.P(id='nav-info',
                          style={'margin': '5px 0', 'font-size': '12px', 'color': '#666', 'font-style': 'italic'}),
                    html.Button('Cambiar Estado', 
                               id='cambiar-estado-btn',
                               n_clicks=0,
                               style={'margin-top': '10px', 'width': '100%', 
                                      'background': '#6c757d', 'color': 'white',
                                      'border': 'none', 'padding': '8px', 
                                      'border-radius': '5px', 'cursor': 'pointer',
                                      'font-size': '12px'})
                ], style={'background': 'white', 'padding': '15px', 'border-radius': '5px', 
                         'margin-top': '5px', 'border': '1px solid #e0e0e0'})
            ], style={'flex': '1', 'margin': '10px'}),
        ], style={'display': 'flex', 'margin': '20px 0', 'padding': '15px', 
                  'background': 'white', 'border-radius': '10px', 'box-shadow': '0 2px 10px rgba(0,0,0,0.1)'}),
        
        # Fila 2: Mapa y KPIs
        html.Div([
            # Mapa (2/3 del ancho)
            html.Div([
                dcc.Loading(
                    id="loading-map",
                    type="circle",
                    children=[
                        dcc.Graph(
                            id='mapa-estaciones',
                            style={'height': '600px', 'border-radius': '10px', 
                                   'box-shadow': '0 4px 8px rgba(0,0,0,0.1)'}
                        )
                    ]
                ),
                html.Div([
                    html.P("Haz clic en una estación para ver su serie temporal", 
                           style={'font-size': '12px', 'color': '#666', 'margin-top': '10px', 'text-align': 'center'})
                ])
            ], style={'flex': '2', 'margin': '10px'}),
            
            # Panel de información y KPIs (1/3 del ancho)
            html.Div([
                html.H3("Información General", 
                        style={'text-align': 'center', 'color': '#1e3c72', 'margin-bottom': '20px'}),
                
                # Tarjetas de KPIs
                html.Div(id='kpi-cards', style={'margin-top': '10px'}),
                
                # Información de estación seleccionada
                html.Div([
                    html.H4("Estación Seleccionada", 
                            style={'color': '#1e3c72', 'margin-top': '30px', 'margin-bottom': '15px'}),
                    html.Div(id='station-info', 
                            style={'background': 'white', 'padding': '15px', 
                                   'border-radius': '8px', 'border-left': '4px solid #1e3c72',
                                   'min-height': '100px', 'box-shadow': '0 2px 5px rgba(0,0,0,0.1)'})
                ])
                
            ], style={'flex': '1', 'background': 'white', 
                      'padding': '20px', 'border-radius': '10px', 
                      'margin': '10px', 'box-shadow': '0 4px 8px rgba(0,0,0,0.1)'})
        ], style={'display': 'flex', 'margin': '20px 0'}),
        
        # Fila 3: Gráficos de series temporales
        html.Div([
            html.Div([
                html.H4("Serie Temporal de Precipitación",
                       style={'color': '#1e3c72', 'margin-bottom': '15px'}),
                dcc.Graph(id='temporal-series', 
                         style={'height': '350px'})
            ], style={'width': '100%', 'background': 'white', 'padding': '20px', 
                      'border-radius': '10px', 'box-shadow': '0 4px 8px rgba(0,0,0,0.1)'})
        ], style={'margin': '20px 0'}),
        
        # Fila 4: Gráficos adicionales
        html.Div([
            # Histograma de precipitación
            html.Div([
                html.H4("Distribución de Precipitación",
                       style={'color': '#1e3c72', 'margin-bottom': '15px'}),
                dcc.Graph(id='precip-histogram', 
                         style={'height': '300px'})
            ], style={'flex': '1', 'margin': '10px', 'background': 'white', 
                      'padding': '20px', 'border-radius': '10px', 
                      'box-shadow': '0 4px 8px rgba(0,0,0,0.1)'}),
            
            # Gráfico por municipio
            html.Div([
                html.H4("Precipitación por Municipio",
                       style={'color': '#1e3c72', 'margin-bottom': '15px'}),
                dcc.Graph(id='municipio-chart', 
                         style={'height': '300px'})
            ], style={'flex': '1', 'margin': '10px', 'background': 'white', 
                      'padding': '20px', 'border-radius': '10px', 
                      'box-shadow': '0 4px 8px rgba(0,0,0,0.1)'})
        ], style={'display': 'flex', 'margin': '20px 0'}),
        
        # Almacenamiento de datos
        dcc.Store(id='precip-data'),
        dcc.Store(id='historical-data'),
        dcc.Store(id='selected-station', data=None),
        dcc.Store(id='map-center', data={'lat': 23.6345, 'lon': -102.5528, 'zoom': 5}),
        dcc.Store(id='current-date', data=None),
        
        # Intervalo para actualizaciones
        dcc.Interval(
            id='interval-update',
            interval=300000,  # 5 minutos
            n_intervals=0,
            disabled=False
        ),
        
        # Pie de página
        html.Div([
            html.Hr(style={'border-color': '#e0e0e0'}),
            html.Div([
                html.P("Sistema Integrado de Hidrología y Alerta Temprana (SIHAH)", 
                       style={'text-align': 'center', 'color': '#1e3c72', 'font-size': '14px', 
                              'margin-bottom': '5px', 'font-weight': 'bold'}),
                html.P(f"Dashboard de Precipitación - Última actualización: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}", 
                       style={'text-align': 'center', 'color': '#666', 'font-size': '12px'})
            ], style={'margin-top': '20px'})
        ], style={'margin-top': '40px'})
    ], id='paso-2', style={'display': 'none'})
    
], style={'padding': '20px', 'font-family': "'Segoe UI', Tahoma, Geneva, Verdana, sans-serif", 
          'background': '#f8f9fa', 'max-width': '1400px', 'margin': '0 auto'})

# Callbacks

@app.callback(
    Output('cargar-estado-btn', 'disabled'),
    Input('estado-selector', 'value')
)
def habilitar_boton_carga(estado):
    """Habilita el botón de carga cuando se selecciona un estado"""
    return estado is None

@app.callback(
    [Output('paso-1', 'style'),
     Output('paso-2', 'style'),
     Output('estado-nombre', 'children'),
     Output('estado-info', 'children'),
     Output('fecha-info', 'children'),
     Output('nav-info', 'children'),
     Output('current-date', 'data'),
     Output('hist-range', 'start_date'),
     Output('hist-range', 'end_date'),
     Output('map-center', 'data')],
    [Input('cargar-estado-btn', 'n_clicks'),
     Input('cambiar-estado-btn', 'n_clicks')],
    [State('estado-selector', 'value')]
)
def cargar_dashboard_estado(n_clicks_cargar, n_clicks_cambiar, estado):
    ctx = dash.callback_context
    
    if not ctx.triggered:
        return {'display': 'block'}, {'display': 'none'}, '', '', '', '', None, None, None, {'lat': 23.6345, 'lon': -102.5528, 'zoom': 5}
    
    trigger_id = ctx.triggered[0]['prop_id'].split('.')[0]
    
    if trigger_id == 'cambiar-estado-btn':
        # Volver al paso 1
        return {'display': 'block'}, {'display': 'none'}, '', '', '', '', None, None, None, {'lat': 23.6345, 'lon': -102.5528, 'zoom': 5}
    
    if trigger_id == 'cargar-estado-btn' and estado:
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Cargando dashboard para estado: {estado}")
        
        # Cargar estaciones del estado
        global df_estaciones_estado, estado_seleccionado, ultima_fecha_estado
        estado_seleccionado = estado
        df_estaciones_estado = get_estaciones_por_estado(estado)
        
        # Obtener la última fecha con datos para el estado
        ultima_fecha_estado = get_ultima_fecha_estado(estado)
        
        # Calcular primer día del año
        primer_dia_año = get_primer_dia_año(ultima_fecha_estado)
        
        # Obtener centro del estado para el mapa
        centro_estado = get_centro_estado(estado)
        
        # Información del estado
        estado_info = f"Estaciones disponibles: {len(df_estaciones_estado)}"
        fecha_info = f"Última fecha con datos: {ultima_fecha_estado.strftime('%d/%m/%Y')}"
        nav_info = "Usa las flechas ◀ ▶ para navegar entre días con datos"
        
        return (
            {'display': 'none'},  # Ocultar paso 1
            {'display': 'block'},  # Mostrar paso 2
            f"{estado}",  # Nombre del estado
            estado_info,  # Info del estado
            fecha_info,  # Info de fecha
            nav_info,  # Info de navegación
            ultima_fecha_estado,  # Almacenar fecha actual
            primer_dia_año,  # Primer día del año
            ultima_fecha_estado,  # Fecha fin histórico (última fecha)
            centro_estado  # Centro del mapa
        )
    
    return {'display': 'block'}, {'display': 'none'}, '', '', '', '', None, None, None, {'lat': 23.6345, 'lon': -102.5528, 'zoom': 5}

# Callback combinado para manejar navegación y actualización de fecha
@app.callback(
    [Output('current-date', 'data', allow_duplicate=True),
     Output('notification', 'children', allow_duplicate=True)],
    [Input('prev-day-btn', 'n_clicks'),
     Input('next-day-btn', 'n_clicks')],
    [State('current-date', 'data'),
     State('estado-nombre', 'children')],
    prevent_initial_call=True
)
def navegar_fechas(n_clicks_prev, n_clicks_next, fecha_actual, estado_nombre):
    ctx = dash.callback_context
    
    if not ctx.triggered or not fecha_actual or not estado_nombre:
        return fecha_actual, html.Div()
    
    trigger_id = ctx.triggered[0]['prop_id'].split('.')[0]
    estado = estado_nombre.replace(' ', '')
    
    # Determinar dirección
    if trigger_id == 'prev-day-btn':
        direccion = -1
        mensaje_direccion = "anterior"
    else:
        direccion = 1
        mensaje_direccion = "siguiente"
    
    # Formatear fecha actual
    fecha_str = formatear_fecha_sql(fecha_actual)
    
    # Convertir a datetime
    if 'T' in fecha_str:
        fecha_actual_obj = datetime.fromisoformat(fecha_str.replace('Z', '+00:00'))
    else:
        fecha_actual_obj = datetime.strptime(fecha_str, '%Y-%m-%d')
    
    nueva_fecha = fecha_actual_obj + timedelta(days=direccion)
    
    # Verificar si hay datos para la nueva fecha
    hay_datos = check_fecha_disponible(fecha_actual, estado, direccion)
    
    if hay_datos:
        # Cargar datos para la nueva fecha
        df_precip = get_precipitacion_por_fecha_estado(nueva_fecha, estado)
        
        if not df_precip.empty:
            notification = html.Div([
                html.P(f"Navegando al día {mensaje_direccion}: {nueva_fecha.strftime('%d/%m/%Y')}",
                      style={'color': '#2e7d32', 'background': '#e8f5e8', 
                             'padding': '15px', 'border-radius': '5px', 
                             'border': '1px solid #2e7d32', 'text-align': 'center',
                             'font-weight': 'bold'})
            ])
            print(f"Navegando al día {mensaje_direccion}: {nueva_fecha}")
            return nueva_fecha, notification
        else:
            notification = html.Div([
                html.P(f"No hay datos para el día {mensaje_direccion} ({nueva_fecha.strftime('%d/%m/%Y')})",
                      style={'color': '#d32f2f', 'background': '#ffebee', 
                             'padding': '15px', 'border-radius': '5px', 
                             'border': '1px solid #d32f2f', 'text-align': 'center',
                             'font-weight': 'bold'})
            ])
            print(f"No hay datos para el día {mensaje_direccion}")
            return fecha_actual, notification
    else:
        notification = html.Div([
            html.P(f"No hay datos disponibles para el día {mensaje_direccion}",
                  style={'color': '#d32f2f', 'background': '#ffebee', 
                         'padding': '15px', 'border-radius': '5px', 
                         'border': '1px solid #d32f2f', 'text-align': 'center',
                         'font-weight': 'bold'})
        ])
        print(f"No hay datos disponibles para el día {mensaje_direccion}")
        return fecha_actual, notification

# Callback para sincronizar el date picker con la fecha actual
@app.callback(
    Output('date-picker', 'date'),
    Input('current-date', 'data')
)
def sincronizar_date_picker(fecha_actual):
    """Sincroniza el date picker con la fecha actual almacenada"""
    return fecha_actual

# Callback para cargar datos
@app.callback(
    [Output('precip-data', 'data'),
     Output('historical-data', 'data'),
     Output('notification', 'children')],
    [Input('load-button', 'n_clicks'),
     Input('interval-update', 'n_intervals'),
     Input('current-date', 'data')],  # Usar data directamente
    [State('hist-range', 'start_date'),
     State('hist-range', 'end_date')]
)
def load_data(n_clicks, n_intervals, selected_date, hist_start, hist_end):
    ctx = dash.callback_context
    
    # Determinar qué desencadenó el callback
    if not ctx.triggered:
        trigger_id = 'load-button'
    else:
        trigger_id = ctx.triggered[0]['prop_id'].split('.')[0]
    
    global estado_seleccionado
    
    if not estado_seleccionado or not selected_date:
        return None, None, html.Div()
    
    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Cargando datos para estado: {estado_seleccionado}")
    print(f"Fecha seleccionada: {selected_date}")
    print(f"Trigger: {trigger_id}")
    
    # Cargar datos de precipitación para la fecha y estado seleccionados
    df_precip = get_precipitacion_por_fecha_estado(selected_date, estado_seleccionado)
    
    # Cargar datos históricos para el estado
    df_hist = get_datos_historicos_estado(hist_start, hist_end, estado_seleccionado)
    
    # Crear notificación
    if df_precip.empty:
        notification = html.Div([
            html.P(f"No se encontraron datos de precipitación para {estado_seleccionado} en la fecha {selected_date}",
                  style={'color': '#d32f2f', 'background': '#ffebee', 
                         'padding': '15px', 'border-radius': '5px', 
                         'border': '1px solid #d32f2f', 'text-align': 'center',
                         'font-weight': 'bold'})
        ])
        print(f"No se encontraron datos para {estado_seleccionado} - {selected_date}")
    else:
        if trigger_id == 'current-date':
            # Si fue por navegación, mostrar mensaje diferente
            notification = html.Div([
                html.P(f"Datos actualizados para {estado_seleccionado}: {len(df_precip)} registros",
                      style={'color': '#2e7d32', 'background': '#e8f5e8', 
                             'padding': '15px', 'border-radius': '5px', 
                             'border': '1px solid #2e7d32', 'text-align': 'center',
                             'font-weight': 'bold'})
            ])
        else:
            notification = html.Div([
                html.P(f"Datos cargados exitosamente para {estado_seleccionado}: {len(df_precip)} registros para {selected_date}",
                      style={'color': '#2e7d32', 'background': '#e8f5e8', 
                             'padding': '15px', 'border-radius': '5px', 
                             'border': '1px solid #2e7d32', 'text-align': 'center',
                             'font-weight': 'bold'})
            ])
        print(f"Datos cargados: {len(df_precip)} registros")
    
    return df_precip.to_json(date_format='iso', orient='split'), \
           df_hist.to_json(date_format='iso', orient='split'), \
           notification

@app.callback(
    [Output('mapa-estaciones', 'figure'),
     Output('kpi-cards', 'children'),
     Output('precip-histogram', 'figure'),
     Output('municipio-chart', 'figure')],
    [Input('precip-data', 'data'),
     Input('historical-data', 'data'),
     Input('map-center', 'data')]
)
def update_main_charts(precip_json, hist_json, map_center):
    global df_estaciones_estado, estado_seleccionado
    
    # Cargar datos de precipitación
    if precip_json:
        df_precip = pd.read_json(precip_json, orient='split')
    else:
        df_precip = pd.DataFrame()
    
    # Obtener centro del mapa con manejo de None
    if map_center and isinstance(map_center, dict):
        centro_lat = map_center.get('lat', 23.6345)
        centro_lon = map_center.get('lon', -102.5528)
        zoom = map_center.get('zoom', 6)
    else:
        centro_lat = 23.6345
        centro_lon = -102.5528
        zoom = 6
    
    if df_precip.empty:
        # Mostrar todas las estaciones del estado sin datos de precipitación
        df_map = df_estaciones_estado.copy()
        
        if df_map.empty:
            # Crear datos de ejemplo si no hay estaciones
            df_map = pd.DataFrame({
                'nombre': [f'Estación {estado_seleccionado}'],
                'latitud': [centro_lat],
                'longitud': [centro_lon],
                'estado': [estado_seleccionado],
                'municipio': ['Capital']
            })
        
        # Crear mapa básico
        fig_map = px.scatter_mapbox(
            df_map,
            lat='latitud',
            lon='longitud',
            hover_name='nombre',
            hover_data={'estado': True, 'municipio': True, 'latitud': False, 'longitud': False},
            zoom=zoom,
            center={"lat": centro_lat, "lon": centro_lon},
            height=600,
            title=f"Estaciones en {estado_seleccionado} (Sin datos de precipitación para la fecha seleccionada)"
        )
        
        fig_map.update_layout(
            mapbox_style="carto-positron",
            margin={"r":0,"t":40,"l":0,"b":0},
            showlegend=False
        )
        
        # KPIs para estado sin datos
        kpi_cards = html.Div([
            html.Div([
                html.H5("Precipitación Total", style={'margin-bottom': '10px'}),
                html.H3("0 mm", style={'color': '#1e3c72', 'font-size': '20px', 'margin': '0'})
            ], style={'background': 'white', 'padding': '15px', 'border-radius': '8px', 
                      'box-shadow': '0 2px 5px rgba(0,0,0,0.1)', 'margin': '5px'}),
            
            html.Div([
                html.H5("Estaciones", style={'margin-bottom': '10px'}),
                html.H3(f"{len(df_map)}", style={'color': '#1e3c72', 'font-size': '20px', 'margin': '0'})
            ], style={'background': 'white', 'padding': '15px', 'border-radius': '8px', 
                      'box-shadow': '0 2px 5px rgba(0,0,0,0.1)', 'margin': '5px'})
        ], style={'display': 'grid', 'grid-template-columns': 'repeat(2, 1fr)', 'gap': '10px'})
        
        # Histograma vacío
        fig_histogram = go.Figure()
        fig_histogram.update_layout(
            title="Distribución de Precipitación",
            paper_bgcolor='white', 
            plot_bgcolor='white',
            height=300,
            annotations=[{
                'text': 'No hay datos para histograma',
                'xref': 'paper',
                'yref': 'paper',
                'showarrow': False,
                'font': {'size': 14, 'color': '#666'}
            }]
        )
        
        # Gráfico por municipio vacío
        fig_municipio = go.Figure()
        fig_municipio.update_layout(
            title="Precipitación por Municipio",
            paper_bgcolor='white', 
            plot_bgcolor='white',
            height=300,
            annotations=[{
                'text': 'No hay datos por municipio',
                'xref': 'paper',
                'yref': 'paper',
                'showarrow': False,
                'font': {'size': 14, 'color': '#666'}
            }]
        )
        
        return fig_map, kpi_cards, fig_histogram, fig_municipio
    
    # 1. CREAR MAPA CON DATOS DE PRECIPITACIÓN
    # Normalizar tamaño para visualización
    if df_precip['precipitacion'].max() > 0:
        df_precip['size_norm'] = df_precip['precipitacion'] / df_precip['precipitacion'].max() * 50
    else:
        df_precip['size_norm'] = 10
    
    fig_map = px.scatter_mapbox(
        df_precip,
        lat='latitud',
        lon='longitud',
        size='size_norm',
        color='precipitacion',
        hover_name='nombre',
        hover_data={
            'municipio': True,
            'precipitacion': ':.1f mm',
            'latitud': False,
            'longitud': False,
            'size_norm': False
        },
        color_continuous_scale=px.colors.sequential.Blues,
        size_max=30,
        zoom=zoom,
        center={"lat": centro_lat, "lon": centro_lon},
        height=600,
        title=f'Precipitación en {estado_seleccionado}'
    )
    
    fig_map.update_layout(
        mapbox_style="carto-positron",
        margin={"r":0,"t":40,"l":0,"b":0},
        showlegend=False,
        coloraxis_colorbar=dict(
            title="Precipitación (mm)",
            thickness=20,
            len=0.5,
            yanchor="middle",
            y=0.5
        )
    )
    
    # 2. CREAR KPI CARDS
    total_precip = df_precip['precipitacion'].sum()
    estaciones_count = len(df_precip)
    max_precip = df_precip['precipitacion'].max()
    avg_precip = df_precip['precipitacion'].mean()
    
    kpi_cards = html.Div([
        html.Div([
            html.H5("Precipitación Total", style={'margin-bottom': '10px', 'color': '#1e3c72'}),
            html.H3(f"{total_precip:.1f} mm", style={'color': '#1e3c72', 'font-size': '24px', 'margin': '0', 'font-weight': 'bold'})
        ], style={'background': 'white', 'padding': '15px', 'border-radius': '8px', 
                  'box-shadow': '0 2px 5px rgba(0,0,0,0.1)', 'margin': '5px'}),
        
        html.Div([
            html.H5("Estaciones Activas", style={'margin-bottom': '10px', 'color': '#1e3c72'}),
            html.H3(f"{estaciones_count}", style={'color': '#1e3c72', 'font-size': '24px', 'margin': '0', 'font-weight': 'bold'})
        ], style={'background': 'white', 'padding': '15px', 'border-radius': '8px', 
                  'box-shadow': '0 2px 5px rgba(0,0,0,0.1)', 'margin': '5px'}),
        
        html.Div([
            html.H5("Máxima Lluvia", style={'margin-bottom': '10px', 'color': '#1e3c72'}),
            html.H3(f"{max_precip:.1f} mm", style={'color': '#d32f2f', 'font-size': '24px', 'margin': '0', 'font-weight': 'bold'})
        ], style={'background': 'white', 'padding': '15px', 'border-radius': '8px', 
                  'box-shadow': '0 2px 5px rgba(0,0,0,0.1)', 'margin': '5px'}),
        
        html.Div([
            html.H5("Promedio", style={'margin-bottom': '10px', 'color': '#1e3c72'}),
            html.H3(f"{avg_precip:.1f} mm", style={'color': '#1e3c72', 'font-size': '24px', 'margin': '0', 'font-weight': 'bold'})
        ], style={'background': 'white', 'padding': '15px', 'border-radius': '8px', 
                  'box-shadow': '0 2px 5px rgba(0,0,0,0.1)', 'margin': '5px'})
    ], style={'display': 'grid', 'grid-template-columns': 'repeat(2, 1fr)', 'gap': '10px'})
    
    # 3. HISTOGRAMA DE PRECIPITACIÓN
    fig_histogram = px.histogram(
        df_precip,
        x='precipitacion',
        nbins=20,
        title='Distribución de Precipitación',
        color_discrete_sequence=['#1e3c72']
    )
    
    fig_histogram.update_layout(
        xaxis_title='Precipitación (mm)',
        yaxis_title='Número de Estaciones',
        plot_bgcolor='white',
        bargap=0.1,
        height=300
    )
    
    # 4. GRÁFICO POR MUNICIPIO
    if 'municipio' in df_precip.columns and not df_precip['municipio'].isna().all():
        df_municipio = df_precip.groupby('municipio').agg({
            'precipitacion': 'sum',
            'nombre': 'count'
        }).reset_index()
        df_municipio = df_municipio.rename(columns={'nombre': 'estaciones'})
        df_municipio = df_municipio.sort_values('precipitacion', ascending=False).head(10)
        
        fig_municipio = px.bar(
            df_municipio,
            x='municipio',
            y='precipitacion',
            color='precipitacion',
            color_continuous_scale=px.colors.sequential.Blues,
            title='Precipitación Total por Municipio'
        )
        
        fig_municipio.update_layout(
            xaxis_title='Municipio',
            yaxis_title='Precipitación (mm)',
            plot_bgcolor='white',
            height=300,
            xaxis_tickangle=-45
        )
    else:
        fig_municipio = go.Figure()
        fig_municipio.update_layout(
            title="Precipitación por Municipio",
            paper_bgcolor='white', 
            plot_bgcolor='white',
            height=300,
            annotations=[{
                'text': 'No hay información de municipio disponible',
                'xref': 'paper',
                'yref': 'paper',
                'showarrow': False,
                'font': {'size': 14, 'color': '#666'}
            }]
        )
    
    return fig_map, kpi_cards, fig_histogram, fig_municipio

@app.callback(
    [Output('temporal-series', 'figure'),
     Output('station-info', 'children')],
    [Input('mapa-estaciones', 'clickData'),
     Input('hist-range', 'start_date'),
     Input('hist-range', 'end_date')]
)
def update_temporal_series(click_data, hist_start, hist_end):
    if not click_data:
        # Sin estación seleccionada
        fig_series = go.Figure()
        fig_series.update_layout(
            title="Selecciona una estación en el mapa para ver su serie temporal",
            paper_bgcolor='white',
            plot_bgcolor='white',
            height=350,
            annotations=[{
                'text': 'Haz clic en cualquier punto del mapa',
                'xref': 'paper',
                'yref': 'paper',
                'showarrow': False,
                'font': {'size': 14, 'color': '#666'}
            }]
        )
        
        station_info = html.Div([
            html.P("Haz clic en una estación en el mapa para ver información detallada",
                   style={'color': '#666', 'text-align': 'center', 'font-style': 'italic'})
        ])
        
        return fig_series, station_info
    
    # Obtener información de la estación clickeada
    point_data = click_data['points'][0]
    nombre_estacion = point_data['hovertext']
    
    # Buscar información de la estación en los datos globales
    global df_estaciones_estado
    estacion_info = df_estaciones_estado[df_estaciones_estado['nombre'] == nombre_estacion]
    
    if not estacion_info.empty:
        estacion = estacion_info.iloc[0]
        lat = estacion['latitud']
        lon = estacion['longitud']
        municipio = estacion.get('municipio', 'N/A')
        id_estacion = estacion.get('id_estacion', 'N/A')
    else:
        lat = point_data.get('lat', 0)
        lon = point_data.get('lon', 0)
        municipio = 'N/A'
        id_estacion = 'N/A'
    
    # Obtener precipitación del punto clickeado
    if 'customdata' in point_data and point_data['customdata']:
        precipitacion = point_data['customdata'][0] if len(point_data['customdata']) > 0 else 'N/A'
    else:
        precipitacion = 'N/A'
    
    # Crear información de la estación
    station_info = html.Div([
        html.H5(nombre_estacion, style={'color': '#1e3c72', 'margin-bottom': '10px', 'font-weight': 'bold'}),
        html.P(f"{municipio}", style={'margin': '5px 0', 'font-size': '14px', 'color': '#666'}),
        html.P(f"ID: {id_estacion}", style={'margin': '5px 0', 'font-size': '13px'}),
        html.P(f"Latitud: {lat:.4f}", style={'margin': '5px 0', 'font-size': '13px'}),
        html.P(f"Longitud: {lon:.4f}", style={'margin': '5px 0', 'font-size': '13px'}),
        html.P(f"Precipitación: {precipitacion if isinstance(precipitacion, str) else f'{precipitacion:.1f} mm'}", 
               style={'margin': '10px 0', 'font-size': '14px', 'color': '#1e3c72', 'font-weight': 'bold'})
    ])
    
    # Obtener serie temporal
    df_serie = get_serie_temporal(nombre_estacion, hist_start, hist_end)
    
    if df_serie.empty:
        fig_series = go.Figure()
        fig_series.update_layout(
            title=f"No hay datos históricos para {nombre_estacion}",
            paper_bgcolor='white',
            plot_bgcolor='white',
            height=350,
            annotations=[{
                'text': 'No se encontraron datos para el rango seleccionado',
                'xref': 'paper',
                'yref': 'paper',
                'showarrow': False,
                'font': {'size': 14, 'color': '#d32f2f'}
            }]
        )
    else:
        # Crear gráfico de serie temporal
        fig_series = go.Figure()
        
        # Línea principal
        fig_series.add_trace(go.Scatter(
            x=df_serie['fecha'],
            y=df_serie['precipitacion'],
            mode='lines+markers',
            name='Precipitación',
            line=dict(color='#1e3c72', width=2),
            marker=dict(size=6, color='#1e3c72'),
            fill='tozeroy',
            fillcolor='rgba(30, 60, 114, 0.2)'
        ))
        
        # Media móvil de 7 días si hay suficientes datos
        if len(df_serie) > 7:
            df_serie['media_movil'] = df_serie['precipitacion'].rolling(window=7).mean()
            fig_series.add_trace(go.Scatter(
                x=df_serie['fecha'],
                y=df_serie['media_movil'],
                mode='lines',
                name='Media Móvil (7 días)',
                line=dict(color='#d32f2f', width=2, dash='dash')
            ))
        
        fig_series.update_layout(
            title=f'Serie Temporal de Precipitación - {nombre_estacion}',
            xaxis_title='Fecha',
            yaxis_title='Precipitación (mm)',
            hovermode='x unified',
            plot_bgcolor='white',
            showlegend=True,
            height=350,
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="right",
                x=1
            )
        )
    
    return fig_series, station_info

# Ejecutar la aplicación
if __name__ == '__main__':
    print("\n" + "="*60)
    print("Dashboard Climatológico SIHAH - Por Pasos")
    print("="*60)
    print(f"Estados disponibles: {len(estados_disponibles)}")
    print("="*60)
    print("\nIniciando servidor...")
    print("\nCuando esté listo, abre tu navegador y visita:")
    print("   http://localhost:8050")
    print("   O desde otros equipos en la red: http://TU_IP:8050")
    print("="*60 + "\n")
    
    # Obtener tu dirección IP local
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ip_local = s.getsockname()[0]
        s.close()
        print(f"Tu IP local es: {ip_local}")
        print(f"Acceso desde la red: http://{ip_local}:8050")
    except:
        ip_local = "0.0.0.0"
        print("No se pudo obtener la IP local, usando 0.0.0.0")
    
    try:
        app.run(debug=True, port=8050, host='0.0.0.0')
    except Exception as e:
        print(f"Error al iniciar el servidor: {e}")
        print("\nSoluciones:")
        print("1. Cierra otras aplicaciones que usen el puerto 8050")
        print("2. Intenta con otro puerto (cambia 'port=8050' a 'port=8051')")
        print("3. Verifica que no haya conflictos de firewall")