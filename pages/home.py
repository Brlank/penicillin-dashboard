import dash
from dash import html, dcc, dash_table, callback, Input, Output, State
import dash_bootstrap_components as dbc
import pandas as pd
from utils import datasets, COLORS, ALARM_LOG  # ALARM_LOG import 필수

dash.register_page(__name__, path='/', order=0)

layout = html.Div([
    # 자동 새로고침을 위한 Interval (1초마다 데이터 확인)
    dcc.Interval(id='home-interval', interval=2000, n_intervals=0),

    # 헤더
    html.H2([html.I(className="fas fa-desktop me-3"), "통합 관제 센터 (Control Tower)"], 
            style={"color": "white", "fontWeight": "bold", "marginBottom": "30px"}),

    # 1. KPI 요약 카드 (기존 코드 유지하되 스타일만 정리)
    dbc.Row(id='kpi-cards-row', className="mb-5"),

    # 2. 실시간 이상 감지 및 조치 현황 (여기가 핵심 수정 부분)
    dbc.Card([
        dbc.CardHeader([
            dbc.Row([
                dbc.Col(html.H4([html.I(className="fas fa-clipboard-check me-2"), "실시간 이상 감지 기록 (Action Items)"], 
                                style={"color": "white", "margin": 0}), width=8),
                dbc.Col(
                    dbc.Button("선택 항목 조치 완료 (Resolve)", id="btn-resolve", color="primary", size="sm"),
                    width=4, className="text-end"
                )
            ])
        ], style={"backgroundColor": "#333"}),
        
        dbc.CardBody([
            dash_table.DataTable(
                id='alarm-table',
                columns=[
                    {'name': 'No.', 'id': 'ID'},
                    {'name': '발생 시각', 'id': 'Timestamp'},
                    {'name': '공정', 'id': 'Process'},
                    {'name': '배치 ID', 'id': 'Batch'},
                    {'name': '공정 시간 (h)', 'id': 'SimTime'},
                    {'name': '경고 메시지', 'id': 'Message'},
                    {'name': '심각도', 'id': 'Level'},
                    {'name': '상태', 'id': 'Status'},
                ],
                data=[],
                row_selectable='multi', # 다중 선택 가능
                selected_rows=[],
                style_table={'height': '400px', 'overflowY': 'auto'},
                style_header={'backgroundColor': '#444', 'color': 'white', 'fontWeight': 'bold', 'textAlign': 'center'},
                style_cell={'backgroundColor': '#222', 'color': '#DDD', 'textAlign': 'center', 'padding': '10px'},
                style_data_conditional=[
                    {'if': {'filter_query': '{Level} = "CRITICAL"'}, 'color': '#FF4444', 'fontWeight': 'bold'},
                    {'if': {'filter_query': '{Level} = "WARNING"'}, 'color': '#FFA500'},
                    {'if': {'filter_query': '{Status} = "Resolved"'}, 'textDecoration': 'line-through', 'color': '#555'}
                ]
            )
        ])
    ], style={"backgroundColor": "#1E1E1E", "border": "1px solid #444"})
])

# --- Callbacks ---

@callback(
    [Output('alarm-table', 'data'), Output('alarm-table', 'selected_rows')],
    [Input('home-interval', 'n_intervals'), Input('btn-resolve', 'n_clicks')],
    [State('alarm-table', 'selected_rows'), State('alarm-table', 'data')]
)
def update_alarm_table(n, resolve_clicks, selected_indices, current_data):
    # 전역 변수 ALARM_LOG 사용
    global ALARM_LOG
    
    ctx = dash.callback_context
    triggered_id = ctx.triggered[0]['prop_id'].split('.')[0]

    # [조치 완료 버튼 클릭 시]
    if triggered_id == 'btn-resolve' and selected_indices and current_data:
        # 선택된 행의 ID를 찾아서 전역 로그의 상태를 'Resolved'로 변경
        selected_ids = [current_data[i]['ID'] for i in selected_indices]
        
        for log in ALARM_LOG:
            if log['ID'] in selected_ids:
                log['Status'] = 'Resolved'
        
        # 선택 초기화
        selected_indices = []

    # 테이블 데이터 갱신 (Resolved 된 것은 맨 아래로 보내거나 유지)
    # 여기서는 Active인 것을 위로, Resolved를 아래로 정렬
    sorted_log = sorted(ALARM_LOG, key=lambda x: (x['Status'] == 'Resolved', -x['ID']))
    
    return sorted_log, selected_indices

@callback(
    Output('kpi-cards-row', 'children'),
    Input('home-interval', 'n_intervals')
)
def update_kpi(n):
    # (기존 KPI 계산 로직을 여기에 넣어서 주기적으로 업데이트)
    summary_cards = []
    for name in ['RC', 'OC', 'APC']:
        df = datasets[name]
        if df is None or df.empty:
            summary_cards.append({'name': name, 'color': COLORS.get(name, '#555'), 'p_conc': 0, 'total_prod_str': "-", 'duration': 0})
            continue

        batch_finals = df.groupby('Batch_ref').last()
        avg_prod = batch_finals['Total_Penicillin'].mean()
        avg_p = batch_finals['P'].mean() if 'P' in batch_finals else 0
        avg_time = batch_finals['Time'].mean() if 'Time' in batch_finals else 0
        
        if avg_prod >= 1_000_000: prod_str = f"{avg_prod/1_000_000:.1f} M"
        elif avg_prod >= 1_000: prod_str = f"{avg_prod/1_000:.1f} K"
        else: prod_str = f"{avg_prod:.1f}"

        summary_cards.append({
            'name': name, 'color': COLORS[name], 
            'p_conc': avg_p, 'total_prod_str': prod_str, 'duration': avg_time
        })

    return [
        dbc.Col(
            dbc.Card([
                dbc.CardHeader(html.H4(f"{item['name']}", style={"color": item['color'], "fontWeight": "bold", "margin": 0}), 
                               style={"backgroundColor": "#252525", "borderBottom": f"2px solid {item['color']}"}),
                dbc.CardBody([
                     html.H5(f"평균 생산량: {item['total_prod_str']}", style={"color": "white"}),
                     html.P(f"평균 공정 시간: {item['duration']:.1f} h", style={"color": "#AAA"})
                ])
            ], style={"backgroundColor": "#1E1E1E", "border": "none", "boxShadow": "0 4px 8px rgba(0,0,0,0.3)"}),
            width=4
        ) for item in summary_cards
    ]