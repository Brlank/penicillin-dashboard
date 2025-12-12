import dash
from dash import dcc, html, Input, Output, State, callback_context, ALL
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
from pathlib import Path

# utils 설정
from utils import COLORS, CONTROL_LIMITS

# --- 데이터 로드 ---
DATA_PATH = Path("data")

def load_dataset(name):
    try:
        df = pd.read_csv(DATA_PATH / f"{name.lower()}_data.csv")
        first_batch = df['Batch_ref'].unique()[0]
        return df[df['Batch_ref'] == first_batch].sort_values('Time').reset_index(drop=True)
    except:
        return pd.DataFrame()

datasets = {
    'RC': load_dataset('RC'),
    'OC': load_dataset('OC'),
    'APC': load_dataset('APC')
}
max_indices = {key: len(df) - 1 if not df.empty else 0 for key, df in datasets.items()}

# --- 앱 초기화 ---
app = dash.Dash(__name__, external_stylesheets=[dbc.themes.CYBORG], suppress_callback_exceptions=True)

# --- 스타일 정의 ---
SIDEBAR_STYLE = {
    "position": "fixed",
    "top": 0,
    "left": 0,
    "bottom": 0,
    "width": "16rem",
    "padding": "2rem 1rem",
    "backgroundColor": "#111111", # 더 어두운 배경
    "borderRight": "1px solid #2E2E2E"
}

CONTENT_STYLE = {
    "marginLeft": "18rem",
    "marginRight": "2rem",
    "padding": "2rem 1rem",
}

CARD_STYLE = {
    "backgroundColor": "#1E1E1E",
    "border": "1px solid #3A3A3A",
    "borderRadius": "10px",
    "padding": "20px",
    "marginBottom": "20px",
    "boxShadow": "0 4px 6px rgba(0,0,0,0.3)"
}

# --- 사이드바 컴포넌트 ---
sidebar = html.Div(
    [
        html.H3("🧪 PenSim", className="display-6", style={"color": "white", "fontWeight": "bold"}),
        html.Hr(),
        html.P("공정 모니터링 시스템", className="lead", style={"fontSize": "14px", "color": "#B0B0B0"}),
        dbc.Nav(
            [
                dbc.NavLink("🏠 Home (요약)", href="/", active="exact", id="link-home", n_clicks=0),
                dbc.NavLink("🟠 RC Process", href="#", active="exact", id="link-rc", n_clicks=0),
                dbc.NavLink("🔵 OC Process", href="#", active="exact", id="link-oc", n_clicks=0),
                dbc.NavLink("🟢 APC Process", href="#", active="exact", id="link-apc", n_clicks=0),
            ],
            vertical=True,
            pills=True,
            id="sidebar-nav"
        ),
        html.Div([
            html.Hr(),
            html.Small("System Status: Online", style={"color": "#00CC66"})
        ], style={"position": "absolute", "bottom": "20px"})
    ],
    style=SIDEBAR_STYLE,
)

# --- 레이아웃 ---
app.layout = html.Div([
    dcc.Store(id='current-page', data='Home'), # 현재 페이지 상태 저장
    dcc.Store(id='store-time-index', data=0),
    dcc.Store(id='store-is-running', data=True),
    dcc.Interval(id='interval-component', interval=100, n_intervals=0),
    
    sidebar,
    html.Div(id="page-content", style=CONTENT_STYLE)
])


# --- [1] 네비게이션 콜백 ---
@app.callback(
    [Output("current-page", "data"),
     Output("link-home", "active"),
     Output("link-rc", "active"),
     Output("link-oc", "active"),
     Output("link-apc", "active")],
    [Input("link-home", "n_clicks"),
     Input("link-rc", "n_clicks"),
     Input("link-oc", "n_clicks"),
     Input("link-apc", "n_clicks")]
)
def navigate(btn1, btn2, btn3, btn4):
    ctx = callback_context
    if not ctx.triggered:
        return "Home", True, False, False, False
    
    button_id = ctx.triggered[0]['prop_id'].split('.')[0]
    
    if button_id == "link-home": return "Home", True, False, False, False
    elif button_id == "link-rc": return "RC", False, True, False, False
    elif button_id == "link-oc": return "OC", False, False, True, False
    elif button_id == "link-apc": return "APC", False, False, False, True
    
    return "Home", True, False, False, False


# --- [2] 타이머 로직 ---
@app.callback(
    [Output('store-time-index', 'data'),
     Output('store-is-running', 'data')],
    [Input('interval-component', 'n_intervals'),
     Input('current-page', 'data')], # 페이지 바뀌면 리셋 여부 결정
    [State('store-time-index', 'data'),
     State('store-is-running', 'data')]
)
def update_timer(n, page, idx, is_running):
    # 페이지가 바뀌거나 Home이면 인덱스 리셋 (선택사항)
    ctx = callback_context
    if ctx.triggered and 'current-page' in ctx.triggered[0]['prop_id']:
        return 0, True

    # Home에서는 타이머 멈춤 (요약만 보기 위해)
    if page == "Home":
        return 0, False

    # 공정 페이지일 때만 카운트
    max_idx = max_indices.get(page, 100)
    if is_running and idx < max_idx:
        return idx + 1, True
    elif idx >= max_idx:
        return idx, False
        
    return idx, is_running


# --- [3] 페이지 콘텐츠 렌더링 ---
@app.callback(
    Output("page-content", "children"),
    [Input("current-page", "data"),
     Input("store-time-index", "data")]
)
def render_content(page, idx):
    # ================= HOME (요약 페이지) =================
    if page == "Home":
        # 3개 공정 성능 비교 데이터 준비 (마지막 시점 기준)
        summary_cards = []
        for p_name, p_color in zip(['RC', 'OC', 'APC'], [COLORS['RC'], COLORS['OC'], COLORS['APC']]):
            df = datasets[p_name]
            if df.empty: continue
            
            last_p = df['P'].iloc[-1]
            total_prod = df['Total_Penicillin'].iloc[-1]
            duration = df['Time'].iloc[-1]
            
            summary_cards.append(
                dbc.Col(
                    html.Div([
                        html.H4(f"{p_name} Process", style={"color": p_color}),
                        html.Hr(style={"borderColor": "#555"}),
                        html.H2(f"{last_p:.2f} g/L", style={"fontWeight": "bold"}),
                        html.Div("최종 농도", style={"color": "#B0B0B0", "fontSize": "12px"}),
                        html.Div(f"총 생산: {total_prod:.1f} g", style={"marginTop": "10px"}),
                        html.Div(f"소요 시간: {duration:.1f} h")
                    ], style={**CARD_STYLE, "borderTop": f"4px solid {p_color}"}),
                    width=4
                )
            )

        # 종합 비교 그래프
        fig = go.Figure()
        for p_name, p_color in zip(['RC', 'OC', 'APC'], [COLORS['RC'], COLORS['OC'], COLORS['APC']]):
            df = datasets[p_name]
            if not df.empty:
                fig.add_trace(go.Scatter(x=df['Time'], y=df['P'], mode='lines', name=p_name, line=dict(color=p_color, width=3)))
        
        fig.update_layout(
            title="공정별 페니실린 농도 성능 비교",
            plot_bgcolor='rgba(30, 30, 30, 0.8)',
            paper_bgcolor='rgba(0,0,0,0)',
            font=dict(color='white'),
            height=500,
            xaxis_title="시간 (h)",
            yaxis_title="농도 (g/L)"
        )

        return html.Div([
            html.H2("📊 종합 요약 (Overview)", style={"marginBottom": "30px", "color": "white"}),
            dbc.Row(summary_cards, className="mb-4"),
            dbc.Row([dbc.Col(dcc.Graph(figure=fig), width=12)])
        ])

    # ================= 공정 상세 페이지 (RC/OC/APC) =================
    else:
        # 기존 로직과 동일 (데이터 슬라이싱 및 그래프)
        df = datasets.get(page, pd.DataFrame())
        if df.empty: return html.Div("데이터 없음")
        
        current_df = df.iloc[:idx+1]
        curr_val = current_df.iloc[-1]
        limits = CONTROL_LIMITS.get(page, {})

        # 그래프
        fig = make_subplots(rows=2, cols=2, vertical_spacing=0.1,
                           subplot_titles=('페니실린 농도 (P)', '총 생산량', '기질 농도 (S)', 
                                         '기질 공급 (Fs)' if page=='APC' else '탄소 발생 (CER)'))
        
        template = dict(plot_bgcolor='rgba(30,30,30,0.8)', paper_bgcolor='rgba(0,0,0,0)', font=dict(color='white'))
        color = COLORS.get(page, '#FFF')

        fig.add_trace(go.Scatter(x=current_df['Time'], y=current_df['P'], line=dict(color=color, width=3), fill='tozeroy'), row=1, col=1)
        fig.add_trace(go.Scatter(x=current_df['Time'], y=current_df['Total_Penicillin'], line=dict(color='#06FFA5', width=3), fill='tozeroy'), row=1, col=2)
        
        # S & Limit
        fig.add_trace(go.Scatter(x=current_df['Time'], y=current_df['S'], line=dict(color='#00B4D8', width=2)), row=2, col=1)
        if 'S' in limits: fig.add_hline(y=limits['S']['UCL'], line_dash="dash", line_color="#FF4444", row=2, col=1)

        # CER or Fs
        y_data = current_df['Fs'] if page == 'APC' else current_df['CER']
        limit_key = 'Fs' if page == 'APC' else 'CER'
        limit_col = '#FFA500' # LCL Color
        
        fig.add_trace(go.Scatter(x=current_df['Time'], y=y_data, line=dict(color='#FF6B35' if page=='APC' else '#06FFA5', width=2)), row=2, col=2)
        if limit_key in limits and limits[limit_key]['LCL']: 
            fig.add_hline(y=limits[limit_key]['LCL'], line_dash="dash", line_color=limit_col, row=2, col=2)

        fig.update_layout(height=600, showlegend=False, **template)
        
        # 진행률 바
        progress_val = (idx / max_indices[page]) * 100
        
        # 알람 박스 생성 (간략화)
        def alarm_badge(label, val, unit, status):
            c = "#00CC66" if status=="NORMAL" else "#FF4444"
            return dbc.Col(html.Div([
                html.Strong(label, style={"color":"#B0B0B0"}),
                html.H4(f"{val:.2f} {unit}", style={"color":"white"}),
                html.Span(status, style={"color":c, "fontWeight":"bold"})
            ], style={**CARD_STYLE, "borderLeft": f"5px solid {c}"}), width=3)
            
        return html.Div([
            dbc.Row([
                dbc.Col(html.H2(f"{page} Process Monitoring", style={"color": color}), width=8),
                dbc.Col(html.Div(f"진행률: {progress_val:.1f}%", className="text-end", style={"color":"white", "fontSize":"20px"}), width=4)
            ], className="mb-4"),
            
            dbc.Row([
                alarm_badge("현재 농도", curr_val['P'], "g/L", "NORMAL"),
                alarm_badge("현재 시간", curr_val['Time'], "h", "NORMAL"),
                # 추가 알람 배지는 공간 관계상 생략하거나 필요시 추가
            ], className="mb-3"),

            dbc.Row(dbc.Col(dcc.Graph(figure=fig))),
            dbc.Progress(value=progress_val, color="warning", style={"height": "5px"}, className="mt-2")
        ])

if __name__ == '__main__':
    app.run(debug=True, port=8050)