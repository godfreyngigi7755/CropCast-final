from models.pipeline import PredictionPipeline

print('Initializing pipeline with expanded dataset...')
pipeline = PredictionPipeline()
print(f'Models trained: {list(pipeline.models.keys())}')

metrics = pipeline.get_model_metrics()
print('\nModel Performance with Expanded Data:')
print(f'{"Crop":<20} | {"R²":>7} | {"RMSE":>8}')
print('-' * 42)
for crop, data in metrics.items():
    r2_val = data['r2'] if data['r2'] is not None else 0
    rmse_val = data['rmse'] if data['rmse'] is not None else 0
    print(f'{crop:<20} | {r2_val:7.3f} | {rmse_val:8.2f}')
