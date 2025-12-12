import dash
from dash import html, dcc
import dash_bootstrap_components as dbc

# Dash 앱 초기화 (use_pages=True 설정이 핵심)
app = dash.Dash(__name__, use_pages=True, external_stylesheets=[dbc.themes.CYBORG])

# [배포용 필수 추가] server 객체 노출
# Gunicorn과 같은 웹 서버가 이 객체를 통해 앱을 실행합니다.
server = app.server 

# 사이드바 디자인
sidebar = html.Div(
    [
        html.H3("🧪 Penicillin", className="display-6", style={"color": "white", "fontWeight": "bold"}),
        html.Hr(),
        html.P("공정 모니터링 시스템", className="lead", style={"fontSize": "14px", "color": "#B0B0B0"}),
        
        # 네비게이션 메뉴 (자동 연결)
        dbc.Nav(
            [
                dbc.NavLink("🏠 Home (요약)", href="/", active="exact"),
                dbc.NavLink("🟠 RC Process", href="/rc-process", active="exact"),
                dbc.NavLink("🔵 OC Process", href="/oc-process", active="exact"),
                dbc.NavLink("🟢 APC Process", href="/apc-process", active="exact"),
            ],
            vertical=True,
            pills=True,
        ),
        
        html.Div([
            html.Hr(),
            html.Small("System: Online", style={"color": "#00CC66"})
        ], style={"position": "absolute", "bottom": "20px", "width": "80%"})
    ],
    style={
        "position": "fixed", "top": 0, "left": 0, "bottom": 0, "width": "16rem",
        "padding": "2rem 1rem", "backgroundColor": "#111111", "borderRight": "1px solid #2E2E2E"
    },
)

# 전체 레이아웃
app.layout = html.Div([
    sidebar,
    # 여기가 페이지 내용이 바뀌는 부분
    html.Div(dash.page_container, style={"marginLeft": "18rem", "padding": "2rem"})
])

if __name__ == "__main__":
    # 배포 시에는 debug=False로 설정하는 것이 좋습니다.
    app.run(debug=False, port=8050)