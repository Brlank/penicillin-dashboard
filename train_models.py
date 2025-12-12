import pandas as pd
import numpy as np
from xgboost import XGBRegressor
import joblib
from pathlib import Path
# utils에서 변경된 함수 가져오기
from utils import process_dataset_independently, DATA_PATH, MODEL_PATH 
import warnings

warnings.filterwarnings('ignore')
MODEL_PATH.mkdir(exist_ok=True)

# 파라미터
rc_best_params = {'n_estimators': 800, 'learning_rate': 0.05, 'max_depth': 6, 'random_state': 42} # 속도를 위해 파라미터 경량화
oc_best_params = {'n_estimators': 800, 'learning_rate': 0.05, 'max_depth': 6, 'random_state': 42}
apc_best_params = {'n_estimators': 800, 'learning_rate': 0.05, 'max_depth': 6, 'random_state': 42}
params_map = {'RC': rc_best_params, 'OC': oc_best_params, 'APC': apc_best_params}

def train_and_save(name):
    print(f"\n🔄 [{name}] 고속 학습 시작 (Target: Productivity)...")
    try:
        df = pd.read_csv(DATA_PATH / f"{name.lower()}_data.csv")
    except: return

    if 'T' in df.columns and df['T'].mean() > 200: df['T'] = df['T'] - 273.15
        
    # 변경된 utils 함수 사용 -> 이제 Productivity가 X에 포함되지 않습니다.
    df_fe, features = process_dataset_independently(df)
    
    df_train = df_fe.dropna()
    X = df_train[features]
    y = df_train['Productivity']
    
    model = XGBRegressor(**params_map[name], n_jobs=-1)
    model.fit(X, y)
    
    bundle = {'model': model, 'features': features}
    save_path = MODEL_PATH / f"{name.lower()}_model.pkl"
    joblib.dump(bundle, save_path)
    print(f"✅ [{name}] 저장 완료! (Features: {len(features)})")

if __name__ == "__main__":
    for proc in ['RC', 'OC', 'APC']:
        train_and_save(proc)