import os
import requests
import grib2io
import rasterio
from rasterio.transform import from_origin
import numpy as np
import argparse

def download_gefs_data(date, hour, fcast_hour, output_dir):
    filename = f"gefs.chem.t{hour}z.a2d_0p25.f{fcast_hour}.grib2"
    url = f"https://noaa-gefs-pds.s3.amazonaws.com/gefs.{date}/{hour}/chem/pgrb2ap25/{filename}"
    output_path = os.path.join(output_dir, filename)

    if os.path.exists(output_path):
        print(f"File {filename} already exists. Skipping download.")
        return output_path

    print(f"Downloading {url}...")
    response = requests.get(url, stream=True)
    if response.status_code == 200:
        with open(output_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        print(f"Downloaded {filename}")
        return output_path
    else:
        print(f"Failed to download {filename}. Status code: {response.status_code}")
        return None

def process_grib_to_tif(grib_path, output_path, var_short_name='totAOD550'):
    print(f"Processing variable {var_short_name} from {grib_path}...")
    g = grib2io.open(grib_path)
    # Search for the message with the desired variable
    msgs = g.select(shortName=var_short_name)

    if not msgs:
        print(f"Variable {var_short_name} not found in {grib_path}")
        return

    msg = msgs[0]
    data = msg.data
    # lats, lons = msg.latlons() # Not strictly needed if we know the grid

    ny, nx = data.shape

    # Define transform and shift data
    # GEFS 0.25 deg usually starts at 90N, 0E
    # We want -180 to 180
    mid = nx // 2
    data = np.roll(data, mid, axis=1)

    res_x = 360.0 / nx
    res_y = 180.0 / (ny - 1)
    transform = from_origin(-180.0, 90.0, res_x, res_y)

    with rasterio.open(
        output_path,
        'w',
        driver='GTiff',
        height=ny,
        width=nx,
        count=1,
        dtype=data.dtype,
        crs='+proj=longlat +ellps=WGS84 +datum=WGS84 +no_defs',
        transform=transform,
    ) as dst:
        dst.write(data, 1)

    print(f"Saved processed data to {output_path}")

def main():
    parser = argparse.ArgumentParser(description='Process GEFS Aerosol Data')
    parser.add_argument('--date', type=str, default='20260218', help='Date in YYYYMMDD')
    parser.add_argument('--hour', type=str, default='12', help='Cycle hour (00, 06, 12, 18)')
    parser.add_argument('--fcast', type=str, default='000', help='Forecast hour (e.g., 000, 003)')
    parser.add_argument('--vars', type=str, default='totAOD550,duAOD550,ssAOD550,so4AOD550,omAOD550,bcAOD550', help='Comma-separated variable short names')

    args = parser.parse_args()

    raw_dir = 'data/gefs/raw'
    processed_dir = 'data/gefs/processed'
    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(processed_dir, exist_ok=True)

    grib_path = download_gefs_data(args.date, args.hour, args.fcast, raw_dir)
    if grib_path:
        vars_to_process = args.vars.split(',')
        for var_name in vars_to_process:
            tif_filename = f"gefs_{var_name}_{args.date}_{args.hour}_f{args.fcast}.tif"
            tif_path = os.path.join(processed_dir, tif_filename)
            process_grib_to_tif(grib_path, tif_path, var_name)

if __name__ == '__main__':
    main()
