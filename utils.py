import pandas as pd
import numpy as np
from pathlib import Path
import joblib
import warnings
import datetime  # 알람 시간 기록용

warnings.filterwarnings('ignore')

# --- [1] 공통 설정 (색상, 관리 기준) ---
COLORS = {'RC': '#FF6B35', 'OC': '#00B4D8', 'APC': '#06FFA5', 'bg': '#1E1E1E'}

CONTROL_LIMITS = {
    'RC': {'S': {'UCL': 3.0, 'LCL': 0.5}, 'CER': {'UCL': None, 'LCL': 0.5}, 'Fg': {'UCL': 35.0, 'LCL': 25.0}, 'pH': {'UCL': 7.0, 'LCL': 6.2}, 'T': {'UCL': 28.0, 'LCL': 24.0}},
    'OC': {'S': {'UCL': 3.0, 'LCL': 0.5}, 'CER': {'UCL': None, 'LCL': 0.5}, 'Fg': {'UCL': 35.0, 'LCL': 25.0}, 'pH': {'UCL': 7.0, 'LCL': 6.2}, 'T': {'UCL': 28.0, 'LCL': 24.0}},
    'APC': {'S': {'UCL': 3.0, 'LCL': 0.5}, 'Fg': {'UCL': 35.0, 'LCL': 25.0}, 'pH': {'UCL': 7.0, 'LCL': 6.2}, 'T': {'UCL': 28.0, 'LCL': 24.0}}
}

DATA_PATH = Path("data")
MODEL_PATH = Path("models")

# --- [2] 전처리 함수 ---
def process_dataset_independently(df):
    # 피쳐로 사용하지 않을 컬럼 제외
    exclude_cols = ['Time', 'Batch_ref', 'Total_Penicillin', 'Yield', 'P', 
                    'S_sim', 'CER_sim', 'Fg_sim', 'Fs_sim', 'Productivity', 'V', 
                    'OUR_sim', 'CER_sim'] 
    
    target_cols = [c for c in df.columns if c not in exclude_cols and pd.api.types.is_numeric_dtype(df[c])]
    
    df_fe = df.copy()
    feature_cols = list(target_cols) 
    
    lags = [1, 2, 3]
    for col in feature_cols:
        for lag in lags:
            feat_name = f"{col}_lag{lag}"
            df_fe[feat_name] = df_fe.groupby('Batch_ref')[col].shift(lag)
        
        roll_name = f"{col}_roll_mean3"
        df_fe[roll_name] = df_fe.groupby('Batch_ref')[col].transform(lambda x: x.shift(1).rolling(window=3).mean())
            
    df_fe = df_fe.fillna(method='bfill').fillna(0)

    new_features = [c for c in df_fe.columns if c not in df.columns and c not in exclude_cols]
    final_features = target_cols + new_features 
    
    return df_fe, final_features

# --- [3] 데이터 로드 함수 ---
def load_dataset(name):
    try:
        file_path = DATA_PATH / f"{name.lower()}_data.csv"
        if not file_path.exists():
            print(f"⚠️ 파일 없음: {file_path}")
            return pd.DataFrame()
        
        df = pd.read_csv(file_path)
        
        if 'Batch_ref' in df.columns:
            df['Batch_ref'] = pd.to_numeric(df['Batch_ref'], errors='coerce').fillna(0).astype(int)
        
        df = df.sort_values(['Batch_ref', 'Time']).reset_index(drop=True)
        
        if 'T' in df.columns and df['T'].mean() > 200:
            df['T'] = df['T'] - 273.15
        
        if 'pH' not in df.columns: df['pH'] = 6.5
        if 'T' not in df.columns: df['T'] = 26.0
        
        df, _ = process_dataset_independently(df)
        
        return df
    except Exception as e:
        print(f"⚠️ {name} 로드 중 치명적 오류: {e}")
        return pd.DataFrame()

# 💡 [중요] 여기서 datasets 변수를 정의해야 다른 파일에서 import 할 수 있습니다.
datasets = {
    'RC': load_dataset('RC'),
    'OC': load_dataset('OC'), 
    'APC': load_dataset('APC')
}

# --- [4] AI 모델 로드 ---
def load_ai_models():
    models = {}
    for name in ['RC', 'OC', 'APC']:
        path = MODEL_PATH / f"{name.lower()}_model.pkl"
        if path.exists():
            try:
                models[name] = joblib.load(path)
                print(f"🧠 {name} AI 모델 로드됨")
            except Exception as e:
                print(f"❌ {name} 모델 로드 실패: {e}")
                models[name] = None
        else:
            print(f"📁 {name} 모델 파일 없음 (train_models.py 실행 필요)")
            models[name] = None
    return models

ai_models = load_ai_models()

# --- [5] 런타임 알람 로그 저장소 (Home 연동용) ---
ALARM_LOG = []

def log_runtime_alarm(process_name, batch_id, sim_time, message, level):
    """
    실행 중 발생한 알람을 전역 리스트에 저장하는 함수
    """
    global ALARM_LOG
    
    # 중복 방지 (같은 배치, 같은 메시지가 1시간 내에 또 발생하면 무시)
    is_duplicate = False
    for log in ALARM_LOG:
        if (log['Process'] == process_name and 
            log['Batch'] == batch_id and 
            log['Message'] == message and 
            abs(log['SimTime'] - sim_time) < 1.0 and 
            log['Status'] == 'Active'):
            is_duplicate = True
            break
    
    if not is_duplicate:
        new_alarm = {
            'ID': len(ALARM_LOG) + 1,
            'Timestamp': datetime.datetime.now().strftime("%H:%M:%S"),
            'Process': process_name,
            'Batch': batch_id,
            'SimTime': round(sim_time, 1),
            'Message': message,
            'Level': level,
            'Status': 'Active'
        }
        ALARM_LOG.insert(0, new_alarm) # 최신 알람을 위로
        print(f"🔔 [New Alarm] {process_name} Batch {batch_id}: {message}")