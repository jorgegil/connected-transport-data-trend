# Loading geodata to postgreSQL using GDAL

These scripts require the installation of GDAL, and eventually if desired the pygdal python bindings.

GDAL is distributed with various tools, like postgresql, OSGEOW, QGIS, and can eventually be accessed 
from those binaries.
However, the best is to install it natively.

## MacOS specifics
On the macOS, the binaries are not so accessible and a app manager is required.
In my case I've opted for the simpler miniforge, that installs a minimal conda framework:
```shell
cd downloads
curl -fsSLo Miniforge3.sh "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-MacOSX-$(uname -m).sh"
bash Miniforge3.sh
conda --version
```

and then created a virtual environment:
```shell
eval "$(/Users/jorgegi/miniforge3/bin/conda shell.zsh hook)"
conda init
conda create -y -n gdal_env python=3.11
conda activate gdal_env 
```

onto which to install GDAL:
```shell
conda install -c conda-forge gdal
gdalinfo --version
```

The condaforge GDAL distribution is split into several packages.
to support POSTGRESQL, RASTER and PARQUET extra installation is required:
```shell
conda install -c conda-forge libgdal-pg
conda install -c conda-forge libgdal-arrow-parquet
conda install -c conda-forge parquet-tools
conda install -c conda-forge libgdal-postgisraster
conda install -c conda-forge postgis
```

For overture one needs a specific CLI package:
```shell
pip install overturemaps
```

After the installations, to access the virtual environment:
```shell
eval "$(/Users/jorgegi/miniforge3/bin/conda shell.zsh hook)"
conda activate gdal_env
gdalinfo --version
```