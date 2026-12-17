import os
# Unit tests opt in to the isolated Mock APIs explicitly. Production defaults to real.
os.environ["MARKET_MODE"] = "test"
