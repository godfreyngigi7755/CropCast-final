from models.pipeline import PredictionPipeline

pipeline = PredictionPipeline()
metrics = pipeline.get_model_metrics()

print('Model Performance with Expanded Dataset (214 total records):')
print(f'{"Crop":<20} | {"R²":>7} | {"RMSE":>8}')
print('-' * 42)
for crop in sorted(metrics.keys()):
    data = metrics[crop]
    r2_val = data['r2'] if data['r2'] is not None else 0
    rmse_val = data['rmse'] if data['rmse'] is not None else 0
    print(f'{crop:<20} | {r2_val:7.3f} | {rmse_val:8.2f}')
