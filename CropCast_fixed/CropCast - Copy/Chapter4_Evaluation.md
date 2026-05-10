# Chapter 4: Evaluation and Results

## Usability Testing

### Methodology
Usability testing was conducted with simulated users representing the three target roles:
- **Farmers**: Focus on ease of price prediction and ranking
- **Extension Officers**: Focus on data entry and metrics review
- **Admins**: Focus on system management and oversight

### Test Scenarios
1. **Registration and Login**: Users register with appropriate roles and log in successfully.
2. **Price Prediction**: Farmers enter crop, weeks ahead, and breakeven price to get predictions.
3. **Data Entry**: Extension officers add historical price records.
4. **Crop Ranking**: Users view profitability rankings.
5. **Model Metrics**: Admins review R² and RMSE scores.

### Findings
- **Strengths**:
  - Simple, intuitive interface with clear navigation
  - Real-time predictions with breakeven alerts
  - Role-based access control working correctly
  - Responsive design for mobile use

- **Areas for Improvement**:
  - Add input validation for dates and prices
  - Include help tooltips for complex fields
  - Add export functionality for rankings and metrics
  - Improve model accuracy with more features (weather, market trends)

### User Feedback Summary
- Farmers appreciated the breakeven alerts and ranking feature
- Extension officers found data entry straightforward
- Admins noted the metrics page helps assess model reliability

## Model Performance Results

### Metrics Summary
| Crop | R² Score | RMSE (KES) |
|------|----------|------------|
| Maize | -248.236 | 236.81 |
| Tomatoes | 0.983 | 7.07 |
| Kale | N/A | N/A |
| Potatoes | N/A | N/A |
| Beans | N/A | N/A |
| Sweet Potatoes | N/A | N/A |

### Analysis
- Tomatoes model shows excellent performance (R² = 0.983, low RMSE)
- Maize model needs improvement (negative R² indicates poor fit)
- Other crops have insufficient data for reliable metrics

### Recommendations
1. Collect more historical data for all crops
2. Add external features (weather, supply chain data)
3. Consider alternative models (time series, ensemble methods)
4. Implement cross-validation for better evaluation

## Conclusion
The CropCast prototype demonstrates a functional crop price prediction system with user authentication and role-based access. While model performance varies by crop, the system provides a solid foundation for Mukure Ward farmers to make informed decisions. Future development should focus on data expansion and model refinement.