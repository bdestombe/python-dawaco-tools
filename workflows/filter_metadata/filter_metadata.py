import pandas as pd

from dawacotools.io import get_daw_filters

filters = get_daw_filters(vervallen_filters_meenemen=True)
print(filters)
today_str = pd.Timestamp.now().strftime("%Y%m%d")
filters.to_excel(f"{today_str} - Filters_incl_vervallen.xlsx")
filters.to_file(f"{today_str} - Filters_incl_vervallen.gpkg", driver="GPKG")
filters.to_file(f"{today_str} - Filters_incl_vervallen.geoJSON", driver="GeoJSON")
