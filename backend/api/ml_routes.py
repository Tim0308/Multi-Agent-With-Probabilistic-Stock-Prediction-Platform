from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
import logging
import numpy as np

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/ml",
    tags=["ml"]
)


# ============================================================================
# Request/Response Models
# ============================================================================

class MLBaselineRequest(BaseModel):
    """Request model for ML baseline predictions"""
    ticker: str = Field(..., description="Stock ticker symbol")
    date: Optional[str] = Field(
        default=None,
        description="Analysis date in YYYY-MM-DD format (defaults to today)"
    )
    horizons: Optional[str] = Field(
        default="1d,7d,14d,30d",
        description="Comma-separated list of horizons (1d, 7d, 14d, 30d)"
    )
    threshold: Optional[float] = Field(
        default=None,
        description="Optional threshold value for probability calculation"
    )


class HorizonPrediction(BaseModel):
    """Prediction for a single time horizon"""
    horizon: str
    mean_return: float
    std_dev: float
    prob_positive: float
    prob_threshold: Optional[float] = None
    threshold_value: Optional[float] = None


class MLBaselineResponse(BaseModel):
    """Response model for ML baseline predictions"""
    ticker: str
    date: str
    predictions: List[HorizonPrediction]


# ============================================================================
# API Endpoints
# ============================================================================

@router.get("/baseline", response_model=MLBaselineResponse)
async def get_ml_baseline(
    ticker: str,
    date: Optional[str] = None,
    horizons: str = "1d,7d,14d,30d",
    threshold: Optional[float] = None
):
    """
    Get LSTM baseline predictions for a stock without running full analysis pipeline.
    
    This endpoint provides isolated ML predictions useful for the ML Lab view.
    
    Args:
        ticker: Stock ticker symbol (e.g., 'NVDA', 'AAPL')
        date: Analysis date in YYYY-MM-DD format (defaults to today)
        horizons: Comma-separated list of horizons (e.g., '1d,7d,14d,30d')
        threshold: Optional threshold value for calculating prob_threshold
    
    Returns:
        MLBaselineResponse with predictions for requested horizons
    
    Example:
        GET /ml/baseline?ticker=NVDA&date=2025-11-20&threshold=5.0
    """
    try:
        # Default to today if no date provided
        if not date:
            date = datetime.now().strftime("%Y-%m-%d")
        
        # Validate date format
        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid date format: {date}. Use YYYY-MM-DD"
            )
        
        # Parse horizons
        horizon_list = [h.strip() for h in horizons.split(",")]
        valid_horizons = ["1d", "7d", "14d", "30d"]
        
        for horizon in horizon_list:
            if horizon not in valid_horizons:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid horizon: {horizon}. Valid: {', '.join(valid_horizons)}"
                )
        
        logger.info(f"ML baseline request: ticker={ticker}, date={date}, horizons={horizon_list}")
        
        # Get LSTM predictor from connection pool
        from db.connection import get_lstm_predictor
        predictor = await get_lstm_predictor()
        
        if not predictor:
            raise HTTPException(
                status_code=500,
                detail="LSTM predictor not initialized"
            )
        
        # Get predictions for all horizons
        try:
            all_predictions = predictor.predict(ticker=ticker, current_date=date)
        except ValueError as e:
            raise HTTPException(
                status_code=400,
                detail=str(e)
            )
        except Exception as e:
            logger.error(f"LSTM prediction error: {e}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Prediction failed: {str(e)}"
            )
        
        # Build response for requested horizons
        predictions = []
        
        for horizon in horizon_list:
            if horizon not in all_predictions:
                continue
            
            pred = all_predictions[horizon]
            mean_return = pred['mean'] * 100  # Convert to percentage
            variance = pred['variance']
            std_dev = np.sqrt(variance) * 100  # Convert to percentage
            prob_positive = pred['prob_positive']
            
            # Calculate threshold probability if requested
            prob_threshold_val = None
            if threshold is not None:
                # Convert threshold to decimal (e.g., 5.0% -> 0.05)
                threshold_decimal = threshold / 100
                
                # Calculate P(return > threshold) using normal CDF
                from scipy import stats
                z = (threshold_decimal - pred['mean']) / np.sqrt(variance)
                prob_threshold_val = 1 - stats.norm.cdf(z)
            
            predictions.append(HorizonPrediction(
                horizon=horizon,
                mean_return=round(mean_return, 4),
                std_dev=round(std_dev, 4),
                prob_positive=round(prob_positive, 4),
                prob_threshold=round(prob_threshold_val, 4) if prob_threshold_val is not None else None,
                threshold_value=threshold
            ))
        
        logger.info(f"ML baseline successful: {len(predictions)} predictions")
        
        return MLBaselineResponse(
            ticker=ticker.upper(),
            date=date,
            predictions=predictions
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in ml-baseline endpoint: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


# ============================================================================
# Forecast Overlay Models
# ============================================================================

class HorizonForecast(BaseModel):
    """Forecast data for a single horizon"""
    horizon: str
    days: int
    mean_prediction: float
    std_dev: float
    upper_band: float  # mean + 1*sigma
    lower_band: float  # mean - 1*sigma
    end_date: str
    end_price: Optional[float] = None
    actual_return: Optional[float] = None
    within_band: Optional[bool] = None


class ForecastOverlayResponse(BaseModel):
    """Response model for forecast overlay chart data with all horizons"""
    ticker: str
    prediction_date: str
    start_price: Optional[float] = None
    horizons: List[HorizonForecast]
    price_data: List[dict]  # [{"date": "2025-11-20", "price": 123.45}, ...]


@router.get("/forecast-overlay", response_model=ForecastOverlayResponse)
async def get_forecast_overlay(
    ticker: str,
    prediction_date: str
):
    """
    Get forecast overlay data for visualization with all horizons.
    
    Returns prediction bands and actual price data for all horizons (1d, 7d, 14d, 30d).
    
    Args:
        ticker: Stock ticker symbol
        prediction_date: Date when prediction was made (YYYY-MM-DD)
    
    Returns:
        ForecastOverlayResponse with all horizon predictions and price data
    """
    try:
        from db.connection import get_pg_pool, get_lstm_predictor
        from datetime import datetime, timedelta
        
        # Parse prediction date
        try:
            pred_date_obj = datetime.strptime(prediction_date, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid date format: {prediction_date}. Use YYYY-MM-DD"
            )
        
        horizon_days = {"1d": 1, "7d": 7, "14d": 14, "30d": 30}
        
        logger.info(f"Forecast overlay: ticker={ticker}, pred_date={prediction_date}, all horizons")
        
        # Get prediction from LSTM model
        predictor = await get_lstm_predictor()
        if not predictor:
            raise HTTPException(
                status_code=500,
                detail="LSTM predictor not initialized"
            )
        
        try:
            all_predictions = predictor.predict(ticker=ticker, current_date=prediction_date)
        except Exception as e:
            logger.error(f"LSTM prediction error: {e}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Prediction failed: {str(e)}"
            )
        
        # Fetch price data from OHLCV table
        pool = await get_pg_pool()
        pred_date_only = pred_date_obj.date()
        
        # Calculate max end date (30 days ahead)
        max_end_date = pred_date_obj + timedelta(days=30)
        today = datetime.now().date()
        query_end_date = min(max_end_date.date(), today)
        
        async with pool.acquire() as conn:
            # Get start price (price on prediction date)
            start_price_result = await conn.fetchrow(
                """
                SELECT close
                FROM ohlcv
                WHERE ticker = $1 AND DATE(ts) = $2
                ORDER BY ts DESC
                LIMIT 1
                """,
                ticker.upper(),
                pred_date_only
            )
            
            # Get all price data from prediction date to 30 days ahead (or today)
            price_rows = await conn.fetch(
                """
                SELECT DATE(ts) as date, close as price
                FROM ohlcv
                WHERE ticker = $1 
                  AND DATE(ts) >= $2 
                  AND DATE(ts) <= $3
                ORDER BY ts ASC
                """,
                ticker.upper(),
                pred_date_only,
                query_end_date
            )
        
        start_price = float(start_price_result['close']) if start_price_result else None
        
        # Build price data list
        price_data = [
            {"date": row['date'].strftime("%Y-%m-%d"), "price": float(row['price'])}
            for row in price_rows
        ]
        
        # Process each horizon
        horizon_forecasts = []
        for horizon_key in ["1d", "7d", "14d", "30d"]:
            if horizon_key not in all_predictions:
                continue
                
            pred = all_predictions[horizon_key]
            mean_return = pred['mean'] * 100  # Convert to percentage
            variance = pred['variance']
            std_dev = np.sqrt(variance) * 100  # Convert to percentage
            
            # Calculate confidence bands (μ ± 1σ) - changed from 2σ
            upper_band = mean_return + std_dev
            lower_band = mean_return - std_dev
            
            # Calculate end date for this horizon
            days_ahead = horizon_days[horizon_key]
            end_date_obj = pred_date_obj + timedelta(days=days_ahead)
            end_date_str = end_date_obj.strftime("%Y-%m-%d")
            
            # Find actual end price if available
            end_price = None
            actual_return = None
            within_band = None
            
            if price_data and start_price:
                # Find price closest to or on end date
                end_date_parsed = end_date_obj.date()
                matching_prices = [
                    p for p in price_data
                    if datetime.strptime(p['date'], "%Y-%m-%d").date() >= end_date_parsed
                ]
                
                if matching_prices:
                    end_price = matching_prices[0]['price']
                    actual_return = ((end_price - start_price) / start_price) * 100
                    within_band = lower_band <= actual_return <= upper_band
            
            horizon_forecasts.append(HorizonForecast(
                horizon=horizon_key,
                days=days_ahead,
                mean_prediction=round(mean_return, 4),
                std_dev=round(std_dev, 4),
                upper_band=round(upper_band, 4),
                lower_band=round(lower_band, 4),
                end_date=end_date_str,
                end_price=round(end_price, 2) if end_price else None,
                actual_return=round(actual_return, 4) if actual_return is not None else None,
                within_band=within_band
            ))
        
        logger.info(f"Forecast overlay successful: {len(price_data)} price points, {len(horizon_forecasts)} horizons")
        
        return ForecastOverlayResponse(
            ticker=ticker.upper(),
            prediction_date=prediction_date,
            start_price=round(start_price, 2) if start_price else None,
            horizons=horizon_forecasts,
            price_data=price_data
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in forecast-overlay endpoint: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )
