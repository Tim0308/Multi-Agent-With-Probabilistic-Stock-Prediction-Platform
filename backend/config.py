# Stock universe definitions
universe = {
    "mag7": ["NVDA", "TSLA", "AAPL", "META", "NFLX", "AMZN", "GOOGL"],
    "spec": ["ORCL", "PLTR", "APP", "RDDT", "TSM", "ACHR", "OKLO", "HOOD", "COIN", "MSTR", "AMD", "SOFI", "GME", "CVNA", "BB", "IBM", "GE", "BA"],
    "indices": ["^GSPC", "^IXIC", "^DJI", "^RUT", "^VIX", "GC=F", "^TNX", "^FVX", "^TYX"],
}

subreddits = {"NVDA": ["NVDA_Stock"], "TSLA": ["TSLA", "teslainvestorsclub"], "AAPL": ["AAPL"], "META": ["FB_Stock"], "NFLX": ["netflixstock"],
              "AMZN": ["amzn"], "GOOGL": [], "ORCL": ["OracleStock"], "PLTR": ["PLTR", "palantir"], "APP": ["AppLovin"],
              "RDDT": ["RDDT"], "TSM": ["TSMC"], "ACHR": ["ACHR"], "OKLO": ["OKLOSTOCK"], "HOOD": ["RobinhoodStock"], "COIN": ["CoinBase"],
              "MSTR": ["MSTR"], "AMD": ["AMD_Stock"], "SOFI": ["sofistock"], "GME": ["GME"], "CVNA": ["CVNA"], "BB": ["BB_Stock"], "IBM": ["IBM"], "GE": [], "BA": ["boeing"]}

backtest_start_date = "2024-09-03"
backtest_end_date = "2025-10-01"
backtest_dates = [
    "2024-09-03",
    "2024-09-23",
    "2024-10-11",
    "2024-10-31",
    "2024-11-20",
    "2024-12-11",
    "2025-01-02",
    "2025-01-23",
    "2025-02-12",
    "2025-03-05",
    "2025-03-25",
    "2025-04-14",
    "2025-05-05",
    "2025-05-23",
    "2025-06-13",
    "2025-07-04",
    "2025-07-24",
    "2025-08-13",
    "2025-09-03",
    "2025-09-23"
  ]

# Macro economic indicators on FRED
monthly_fred = {
    "INDPRO": "Industrial Production Index",
    "TCU": "Capacity Utilization: Total Industry",
    "UNRATE": "Unemployment Rate",
    "PAYEMS": "All Employees: Total Nonfarm Payrolls",
    "CIVPART": "Labor Force Participation Rate",
    "CPIAUCSL": "Consumer Price Index for All Urban Consumers (CPI, headline)",
    "CPILFESL": "Consumer Price Index for All Urban Consumers: Core CPI (ex food & energy)",
    "PCEPI": "Personal Consumption Expenditures Price Index (PCE, headline)",
    "PCEPILFE": "Personal Consumption Expenditures Price Index: Core (ex food & energy)",
    "RSXFS": "Advance Retail Sales: Retail and Food Services Excluding Motor Vehicles",
    "PCE": "Personal Consumption Expenditures",
    "M2SL": "M2 Money Stock (seasonally adjusted)",
    "BUSLOANS": "Commercial and Industrial Loans, All Commercial Banks",
    "UMCSENT": "University of Michigan: Consumer Sentiment",
    "PPIACO": "Producer Price Index: All Commodities",
    "FEDFUNDS": "Effective Federal Funds Rate (daily, published monthly avg)"
    }

quarterly_fred = {
    "GDP": "Gross Domestic Product, Real (chained 2017 dollars)",
    "GDPDEF": "Gross Domestic Product: Implicit Price Deflator",
    "NETEXP": "Net Exports of Goods and Services (Trade Balance)"
    }

daily_fred = {
    "BAA10Y": "Moody's Baa Corporate Bond Yield Relative to Yield on 10-Year Treasury",
    "DGS1MO": "Market Yield on U.S. Treasury Securities, 1-Month",
    "DGS2": "Market Yield on U.S. Treasury Securities, 2-Year",
    "DGS10": "Market Yield on U.S. Treasury Securities, 10-Year",
    "DGS30": "Market Yield on U.S. Treasury Securities, 30-Year",
    "VIXCLS": "CBOE Volatility Index: VIX (daily closing value)",
    "DTWEXBGS": "Trade Weighted U.S. Dollar Index: Broad, Goods",
    "DCOILWTICO": "Crude Oil Prices: West Texas Intermediate (WTI)",
}


# MongoDB collections
mongo_collections = ["earnings", "income_stmt", "earnings_call", "news"]