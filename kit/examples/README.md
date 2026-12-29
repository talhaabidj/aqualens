# Checking scientific library upgrades

From the kit source directory, install the kit and run each adapter in a fresh
Python 3.12 environment. The optional libraries are pinned to the versions
tested here. Install them separately from the core wheel.

```sh
python -m pip install -r examples/solar/requirements.txt
science-gate check --config examples/solar/science-gate.toml --report-dir reports/solar
python -m pip install -r examples/pressure/requirements.txt
science-gate check --config examples/pressure/science-gate.toml --report-dir reports/pressure
```

These are local compatibility tests with synthetic inputs. Neither project
has been asked to endorse them. They cover specific input conventions and
cannot validate an entire library or a field deployment.

## Solar geometry with pvlib 0.16.2

[pvlib.irradiance.aoi](https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.irradiance.aoi.html)
returns the angle in degrees between the panel normal and the sun. A horizontal
panel sees the zenith angle of 30°. With a 30° tilt and opposing azimuths,
the two angles add to 60°. Rotating both azimuths by 90° preserves the angle.
The absolute tolerance of one millionth of a degree allows numerical roundoff
in these two geometries.

In a copy of `solar/truth/cases/opposite.json`, change the solar azimuth
from 0° to 180°. The result is still physically possible. The check reports
60° → 0° and exits with 4.

## Station pressure with PyEt 1.5.0

[PyEt calc_press](https://pyet.readthedocs.io/en/latest/api/generated/generated/pyet.meteo_utils.calc_press.html)
takes elevation in metres and returns pressure in kPa.
[FAO-56, chapter 3, equation 7](https://www.fao.org/4/x0490e/x0490e07.htm)
gives 101.3 kPa at sea level and about 81.756 kPa at 1,800 m. The tolerance
of 0.001 kPa covers rounding to three decimals. Pressure must be positive
and decrease over the next 100 m in these cases.

In a copy of `pressure/truth/cases/highland.json`, pass 5905.511811023622
(the height in feet) as metres. The pressure drops to about 48.398 kPa.
Both physical rules still pass. The reference comparison exits with 4.

## Using these checks in a project

Start with a representative case you can justify independently. Run the check
before and after an upgrade with the same inputs, then compare both reports.
Record the library versions, units and reason for any accepted drift. If you
find a reproducible discrepancy, isolate it before contacting the library.
