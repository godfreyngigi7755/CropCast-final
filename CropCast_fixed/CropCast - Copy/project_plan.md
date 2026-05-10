# CropCast Implementation Plan

## Step 1: Scaffold and environment
- Create the project structure and initial files.
- Install Python dependencies.
- Confirm the app can start and display a landing page.

## Step 2: Data model and sample dataset
- Define crop price CSV format.
- Add sample historical price data for one or more crops.
- Implement data preparation and feature engineering.

## Step 3: Regression pipeline
- Train a separate linear regression model per crop.
- Save trained models with joblib.
- Validate with sample data and compute R² / RMSE.
- Results: Maize R² = -248.236 (poor), Tomatoes R² = 0.875 (good), RMSE = 3.54

## Step 4: Flask web app
- Build routes for price prediction and dashboard.
- Add farmer input form and server-side prediction logic.
- Implement breakeven alert and crop selection UI.

## Step 5: UI and usability
- Create responsive templates using Tailwind or plain CSS.
- Add a dashboard view with prediction details.
- Keep the UI simple for mobile devices.

## Step 6: Testing and iteration
- Test the full prediction flow with sample data.
- Verified: Tomatoes prediction = 1045.00 KES, alert triggered when below breakeven.
- Refine model inputs and forms.

## Step 7: Document results and next steps
- Prepare Chapter 4 with metrics and usability findings.
- Expand to all six crops with more data.
- Add database integration and user auth.
