import dash
from dash import html, dcc, callback, Input, Output, State, callback_context
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import numpy as np
import pandas as pd
from utils import datasets, COLORS, CONTROL_LIMITS, ai_models, process_dataset_independently, log_runtime_alarm

dash.register_page(__name__, path='/apc-process', order=3)

batch_options = []
if datasets['APC'] is not None and not datasets['APC'].empty:
    raw_batches = sorted(datasets['APC']['Batch_ref'].unique())
    batch_options = [{'label': f'Batch #{b}', 'value': b} for b in raw_batches if 61 <= b <= 90]
    initial_batch = batch_options[0]['value'] if batch_options else None

layout = html.Div([
    dcc.Store(id='apc-idx', data=0), 
    dcc.Store(id='apc-run', data=True),
    dcc.Interval(id='apc-timer', interval=500, n_intervals=0),

    dbc.Row([
        dbc.Col(html.H2([html.I(className="fas fa-flask me-2"), "APC Process"], style={"color": COLORS['APC'], "fontWeight": "bold"}), width=5),
        dbc.Col(dcc.Dropdown(id='apc-batch-select', options=batch_options, value=initial_batch, clearable=False, style={"color": "black", "borderRadius": "5px"}), width=3),
        dbc.Col(
            dbc.ButtonGroup([
                dbc.Button([html.I(className="fas fa-play me-2"), "재생/정지"], id="apc-play", color="success", outline=True),
                dbc.Button([html.I(className="fas fa-undo me-2"), "리셋"], id="apc-reset", color="danger", outline=True),
            ], size="md", className="w-100"), 
            width=4, className="text-end"
        )
    ], className="align-items-center mb-3"),
    
    html.Hr(style={"borderColor": "#555"}),

    dbc.Card([
        dbc.CardBody([
            html.H5([html.I(className="fas fa-sliders-h me-2"), "입력 변수 변동성 (Input Noise)"], className="card-title", style={"color": "white", "fontSize": "16px"}),
            dcc.Slider(id='apc-noise-slider', min=0, max=0.2, step=0.01, value=0, marks={0: 'Original', 0.1: '10%', 0.2: '20%'}, tooltip={"placement": "bottom", "always_visible": True}),
        ])
    ], style={"backgroundColor": "#2A2A2A", "border": "1px solid #444", "marginBottom": "20px"}),

    dbc.Progress(id="apc-bar", value=0, label="0%", color="success", striped=True, animated=True, style={"height": "20px", "marginBottom": "20px", "backgroundColor": "#333"}),
    dbc.Row(id='apc-badges', className="mb-4"),
    dcc.Graph(id='apc-graph', style={"height": "750px"}),
])

@callback(
    [Output('apc-idx', 'data'), Output('apc-run', 'data'), Output('apc-play', 'children'), Output('apc-play', 'color')],
    [Input('apc-timer', 'n_intervals'), Input('apc-play', 'n_clicks'), Input('apc-reset', 'n_clicks'), Input('apc-batch-select', 'value')],
    [State('apc-idx', 'data'), State('apc-run', 'data')]
)
def control_timer(n, play_click, reset_click, batch_id, idx, is_running):
    ctx = callback_context
    if not ctx.triggered: 
        btn_content = [html.I(className="fas fa-pause me-2"), "일시정지"] if is_running else [html.I(className="fas fa-play me-2"), "재생"]
        btn_color = "warning" if is_running else "success"
        return idx, is_running, btn_content, btn_color

    trig = ctx.triggered[0]['prop_id'].split('.')[0]
    
    if trig == 'apc-reset' or trig == 'apc-batch-select':
        return 0, True, [html.I(className="fas fa-pause me-2"), "일시정지"], "warning"
    
    if trig == 'apc-play':
        new_state = not is_running
        content = [html.I(className="fas fa-pause me-2"), "일시정지"] if new_state else [html.I(className="fas fa-play me-2"), "재생"]
        color = "warning" if new_state else "success"
        return idx, new_state, content, color
    
    df = datasets['APC']
    if df is None or df.empty or batch_id is None: return 0, False, [html.I(className="fas fa-play me-2"), "재생"], "secondary"
    
    full_batch_df = df[df['Batch_ref'] == batch_id].sort_values('Time').reset_index(drop=True)
    batch_len = len(full_batch_df)
    
    if batch_len == 0: return 0, False, [html.I(className="fas fa-play me-2"), "재생"], "secondary"

    max_idx = batch_len - 1
    
    if is_running:
        current_data = full_batch_df.iloc[min(idx, max_idx)]
        c_time = current_data['Time']
        c_s = current_data['S']

        # [자동 종료 로직] 150시간 이후 S > 3.0 이면 강제 정지
        if c_time > 150.0 and c_s > 3.0:
             return idx, False, [html.I(className="fas fa-stop-circle me-2"), "자동 종료됨"], "danger"

        if idx < max_idx:
            return idx + 1, True, [html.I(className="fas fa-pause me-2"), "일시정지"], "warning"
        else:
            return max_idx, False, [html.I(className="fas fa-redo me-2"), "다시보기"], "info"
            
    return idx, is_running, [html.I(className="fas fa-play me-2"), "재생"], "success"

@callback(
    [Output('apc-graph', 'figure'), Output('apc-badges', 'children'), Output('apc-bar', 'value'), Output('apc-bar', 'label')],
    [Input('apc-idx', 'data'), Input('apc-batch-select', 'value'), Input('apc-noise-slider', 'value')]
)
def update_view(idx, batch_id, noise_level):
    df = datasets['APC']
    if df is None or df.empty or batch_id is None: return go.Figure(), [], 0, "No Data"
    
    full_batch_df = df[df['Batch_ref'] == int(batch_id)].sort_values('Time').reset_index(drop=True)
    if full_batch_df.empty: return go.Figure(), [], 0, "No Data"

    cur_idx = min(idx, len(full_batch_df) - 1)
    if cur_idx < 0: cur_idx = 0

    if noise_level is None or noise_level == 0:
        sim_df = full_batch_df
        sim_df_fe, _ = process_dataset_independently(sim_df)
        cur_viz = sim_df.iloc[:cur_idx+1]
        cur_input = sim_df_fe.iloc[:cur_idx+1]
        cur_viz = cur_viz.assign(
            S_sim=cur_viz['S'],         
            Fs_sim=cur_viz.get('Fs', 0),
            Fg_sim=cur_viz['Fg']
        )
    else:
        sim_df = full_batch_df.copy()
        noise = np.random.normal(1, noise_level, len(sim_df))
        
        sim_df['S'] = np.maximum(0, sim_df['S'] * noise)
        if 'Fs' in sim_df.columns: sim_df['Fs'] = np.maximum(0, sim_df['Fs'] * noise)
        sim_df['Fg'] = np.maximum(0, sim_df['Fg'] * noise)
        
        sim_df_fe, _ = process_dataset_independently(sim_df)
        cur_viz = sim_df.iloc[:cur_idx+1]
        cur_input = sim_df_fe.iloc[:cur_idx+1]
        cur_viz = cur_viz.assign(
            S_sim=cur_viz['S'], 
            Fs_sim=cur_viz.get('Fs', 0), 
            Fg_sim=cur_viz['Fg']
        )

    val = cur_viz.iloc[-1]
    actual_total = cur_viz['Total_Penicillin'].values

    bundle = ai_models.get('APC')
    pred_prod = np.zeros(len(cur_viz))
    pred_total = np.zeros(len(cur_viz))
    
    if bundle and bundle['model']:
        try:
            model = bundle['model']
            feats = bundle['features']
            valid_feats = [f for f in feats if f in cur_input.columns]
            
            if len(valid_feats) == len(feats):
                X_input = cur_input[feats].fillna(0)
                pred_raw = model.predict(X_input)
                pred_prod = np.maximum(0, pred_raw)
                dt = cur_viz['Time'].diff().fillna(0).values
                vol = cur_viz['V'].values if 'V' in cur_viz.columns else np.ones(len(cur_viz)) * 1000.0
                step_production = pred_prod * vol * dt
                
                valid_totals = cur_viz['Total_Penicillin'][cur_viz['Total_Penicillin'] > 1e-10]
                first_valid_total = valid_totals.iloc[0] if not valid_totals.empty else 0
                if len(step_production) > 0: step_production[0] = first_valid_total
                pred_total = np.cumsum(step_production)
        except Exception as e:
            print(f"APC Error: {e}")

    current_time = val['Time']
    
    # [1] Fs (기질 주입) 이상 탐지
    fs_alert_text = None
    fs_alert_color = None
    if cur_idx > 0:
        prev_val = cur_viz.iloc[-2]
        d_time = current_time - prev_val['Time']
        d_fs = val['Fs_sim'] - prev_val['Fs_sim']
        fs_slope = d_fs / d_time if d_time > 0 else 0
        
        if current_time > 10.0 and val['Fs_sim'] < 1.0:
            fs_alert_text = "🚨 펌프 이상 (공급 중단)"
            fs_alert_color = "#FF4444"
        elif fs_slope < -15.0 and val['Fs_sim'] > 1.0:
            fs_alert_text = f"📉 주입량 급감 (Slope: {fs_slope:.1f})"
            fs_alert_color = "#FFA500"
    if fs_alert_text:
        log_runtime_alarm("APC", int(batch_id), current_time, fs_alert_text, "CRITICAL" if "펌프" in fs_alert_text else "WARNING")

    # [2] Fg 급락 감지
    fg_alert_text = None
    fg_alert_color = None
    if cur_idx > 0:
        prev_val = cur_viz.iloc[-2]
        prev_fg = prev_val['Fg_sim']
        curr_fg = val['Fg_sim']
        if prev_fg > 1.0: 
            fg_change_ratio = (curr_fg - prev_fg) / prev_fg
            if fg_change_ratio <= -0.2:
                fg_alert_text = f"📉 공기 주입 급락 ({fg_change_ratio*100:.1f}%)"
                fg_alert_color = "#FF4444"
                log_runtime_alarm("APC", int(batch_id), current_time, fg_alert_text, "WARNING")

    # [3] S 경고
    current_S = val['S'] 
    s_alert_text = f"S: {current_S:.2f}g/L (정상)"
    s_alert_status = "NORMAL"

    if current_S > 3.0:
        if current_time < 30.0:
            s_alert_status = "WARNING"
            s_alert_text = f"🚨 S 농도(초반): 기질 감소 필요 ({current_S:.2f}g/L)"
        elif current_time > 150.0:
            s_alert_status = "CRITICAL"
            s_alert_text = f"🛑 S 농도(후반): 자동 공정 종료 ({current_S:.2f}g/L)"
        else:
            s_alert_status = "WARNING"
            s_alert_text = f"⚠️ S 농도(중반): 목표 초과 ({current_S:.2f}g/L)"
            
    s_alert_status_color = "#00CC66"
    if s_alert_status == "WARNING":
        s_alert_status_color = "#FFA500"
        log_runtime_alarm("APC", int(batch_id), current_time, s_alert_text, "WARNING")
    elif s_alert_status == "CRITICAL":
        s_alert_status_color = "#FF4444" 
        log_runtime_alarm("APC", int(batch_id), current_time, s_alert_text, "CRITICAL")

    # 레이아웃
    fig = make_subplots(rows=2, cols=3, vertical_spacing=0.15, horizontal_spacing=0.05, 
                        row_heights=[0.65, 0.35], 
                        specs=[[{"colspan": 2}, None, {}], 
                               [{}, {}, {}]],
                        # 제목 수정: S, Fs, Fg
                        subplot_titles=("총 생산량 (Total Production)", "생산성 (Productivity)",
                                        "기질 (Substrate, S)", "기질 주입율 (Feed, Fs)", "공기 공급율 (Fg)")) 
                        
    fig.update_layout(plot_bgcolor='rgba(30,30,30,0.8)', paper_bgcolor='rgba(0,0,0,0)', 
                      font=dict(color='white', size=11), showlegend=False, 
                      margin=dict(t=30, l=40, r=40, b=40))

    fig.update_yaxes(title_text="질량 (g)", row=1, col=1)
    fig.update_yaxes(title_text="생산율 (g/L/h)", row=1, col=3) 
    fig.update_yaxes(title_text="농도 (g/L)", row=2, col=1)
    fig.update_yaxes(title_text="주입율 (L/h)", row=2, col=2) 
    fig.update_yaxes(title_text="유량 (L/h)", row=2, col=3)
    
    fig.update_xaxes(title_text="시간 (h)", row=2, col=1)
    fig.update_xaxes(title_text="시간 (h)", row=2, col=2)
    fig.update_xaxes(title_text="시간 (h)", row=2, col=3)

    # (1,1) Total
    fig.add_trace(go.Scattergl(x=cur_viz['Time'], y=actual_total, mode='lines', line=dict(color='#06FFA5', width=3), name='실제 총생산량'), row=1, col=1)
    if len(pred_total) > 0:
        l_col = '#FFEA00' if (noise_level is None or noise_level == 0) else '#FF4444'
        fig.add_trace(go.Scattergl(x=cur_viz['Time'], y=pred_total, mode='lines', line=dict(color=l_col, width=2, dash='dot'), name='AI 예측 총생산량'), row=1, col=1)

    fig.add_annotation(xref="x domain", yref="y domain", x=0.03, y=0.9, text="실제 총생산량", font=dict(color='#06FFA5', size=10), showarrow=False, align="left", row=1, col=1)
    fig.add_annotation(xref="x domain", yref="y domain", x=0.03, y=0.8, text="AI 예측 총생산량", font=dict(color='#FFEA00', size=10), showarrow=False, align="left", row=1, col=1)

    # (1,3) Productivity
    act_prod = cur_viz['Productivity'] if 'Productivity' in cur_viz.columns else np.zeros(len(cur_viz))
    fig.add_trace(go.Scattergl(x=cur_viz['Time'], y=act_prod, mode='lines', line=dict(color='#00B4D8', width=3), name='실제 생산성'), row=1, col=3)
    if len(pred_prod) > 0:
        l_col = '#FFEA00' if (noise_level is None or noise_level == 0) else '#FF4444'
        fig.add_trace(go.Scattergl(x=cur_viz['Time'], y=pred_prod, mode='lines', line=dict(color=l_col, width=2, dash='dot'), name='AI 예측 생산성'), row=1, col=3)

    fig.add_annotation(xref="x domain", yref="y domain", x=0.05, y=0.9, text="실제 생산성", font=dict(color='#00B4D8', size=10), showarrow=False, align="left", row=1, col=3)
    fig.add_annotation(xref="x domain", yref="y domain", x=0.05, y=0.8, text="AI 예측 생산성", font=dict(color='#FFEA00', size=10), showarrow=False, align="left", row=1, col=3)

    # (2,1) S (Pink) - 복구 및 적용
    fig.add_trace(go.Scattergl(x=cur_viz['Time'], y=cur_viz['S_sim'], mode='lines', line=dict(color='#FF4081', width=2), name='기질 (S)'), row=2, col=1)
    fig.add_hline(y=3.0, line_dash="dot", line_color=s_alert_status_color, line_width=1, row=2, col=1)
    
    if s_alert_status != "NORMAL":
        fig.add_annotation(
            x=val['Time'], y=val['S_sim'], text=s_alert_text, 
            xref="x2", yref="y2", showarrow=True, arrowhead=2, ax=0, ay=-40,
            font=dict(color=s_alert_status_color), bgcolor="rgba(30, 30, 30, 0.7)", bordercolor=s_alert_status_color,
            row=2, col=1
        )

    # (2,2) Fs (Orange)
    fig.add_trace(go.Scattergl(x=cur_viz['Time'], y=cur_viz['Fs_sim'], mode='lines', line=dict(color='#FF9100', width=2), name='주입 (Fs)'), row=2, col=2)
    if fs_alert_text:
        fig.add_annotation(
            x=val['Time'], y=val['Fs_sim'], text=fs_alert_text,
            xref="x3", yref="y3", showarrow=True, arrowhead=2, ax=0, ay=-30,
            font=dict(color=fs_alert_color, size=10), bgcolor="rgba(30, 30, 30, 0.8)", bordercolor=fs_alert_color,
            row=2, col=2
        )

    # (2,3) Fg (Purple)
    fig.add_trace(go.Scattergl(x=cur_viz['Time'], y=cur_viz['Fg_sim'], mode='lines', line=dict(color='#9C27B0', width=2), name='공기 (Fg)'), row=2, col=3)
    if fg_alert_text:
        fig.add_annotation(
            x=val['Time'], y=val['Fg_sim'], text=fg_alert_text,
            xref="x3", yref="y3", showarrow=True, arrowhead=2, ax=0, ay=30,
            font=dict(color=fg_alert_color, size=10), bgcolor="rgba(30, 30, 30, 0.8)", bordercolor=fg_alert_color,
            row=2, col=3
        )
    
    valid_indices = actual_total > 10.0
    mape_str = "N/A"
    
    if np.any(valid_indices) and len(pred_total) == len(actual_total):
        abs_diff = np.abs(actual_total[valid_indices] - pred_total[valid_indices])
        abs_actual = np.abs(actual_total[valid_indices])
        if np.any(abs_actual > 0):
            mape_value = np.mean(abs_diff[abs_actual > 0] / abs_actual[abs_actual > 0]) * 100
            mape_str = f"{mape_value:.2f} %"

    # [MAPE 수정]
    cur_act_total = actual_total[-1] if len(actual_total) > 0 else 0
    cur_pred_total = pred_total[-1] if len(pred_total) > 0 else 0

    if cur_act_total > 5.0:
        inst_mape = (abs(cur_act_total - cur_pred_total) / cur_act_total) * 100
        mape_str = f"{inst_mape:.2f} %"

    def format_val(n, is_prod=False):
        if isinstance(n, str): return n 
        if n is None or np.isnan(n): return "0.00"
        # Productivity 소수점 4자리
        if is_prod: return f"{n:.4f}"
        # Total Production 소수점 1자리
        if n >= 1_000_000_000: return f"{n/1_000_000_000:.1f} B"
        if n >= 1_000_000: return f"{n/1_000_000:.1f} M"
        if n >= 1_000: return f"{n/1_000:.1f} K"
        return f"{n:.1f}"

    def badge(lbl, v, unit, status="NORMAL"):
        c = "#00CC66" if status=="NORMAL" else "#FF4444"
        val_s = format_val(v, "생산성" in lbl)
        
        if lbl == "AI 예측 성능 (MAPE)":
            val_s = v
            try:
                mape_val = float(v.split()[0])
                c = "#FFEA00" if mape_val < 10.0 else "#FF4444" 
            except: c = "#FF4444"
        
        # [수정] S 농도 5자리
        if lbl == "S 농도 상태": 
            val_s = f"{v:.5f}"

        if status == "WARNING": c = "#FFA500"; val_s = val_s if lbl == "S 농도 상태" else val_s
        elif status == "CRITICAL": c = "#FF4444"; val_s = val_s if lbl == "S 농도 상태" else val_s
            
        width_val = 4 if lbl == "S 농도 상태" else 2
        return dbc.Col(html.Div([
            html.Small(lbl, style={"color":"#AAA", "fontSize":"11px"}),
            html.H4(f"{val_s} {unit}", style={"color":"white", "fontWeight":"bold", "margin":"2px 0"}),
        ], style={"backgroundColor":"#252525", "padding":"10px", "borderRadius":"6px", "borderLeft":f"3px solid {c}", "boxShadow": "0 2px 4px rgba(0,0,0,0.2)"}), width=width_val)

    ai_p = pred_prod[-1] if len(pred_prod) > 0 else 0
    ai_t = pred_total[-1] if len(pred_total) > 0 else 0
    act_t = actual_total[-1] if len(actual_total) > 0 else 0

    badges = [
        badge("실제 총 생산량", act_t, "g"),
        badge("AI 예측 총생산", ai_t, "g"),
        badge("AI 예측 생산성", ai_p, "g/L/h"),
        badge("AI 예측 성능 (MAPE)", mape_str, ""),
        badge("S 농도 상태", current_S, "g/L", status=s_alert_status),
    ]

    max_len = len(full_batch_df) - 1
    prog = (min(idx, max_len) / max_len) * 100 if max_len > 0 else 0
    return fig, badges, prog, f"{prog:.1f}%"