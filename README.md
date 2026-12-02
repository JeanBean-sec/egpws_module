### Demo

https://github.com/user-attachments/assets/57226710-5744-4b73-9d79-94396e3318d0

### Mode 1 simulation

The Mode 1 Sink Rate and Pull Up equations are available as headless functions in
`mode1.py`. Altitude is AGL in feet; descent rate is in ft/min, with descent
represented by negative values. Pull Up takes precedence over the Sink Rate
output, matching the original implementation.

Run the interactive Streamlit simulation:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

The dashboard supports editable altitude waypoints or seeded random profiles,
configurable time steps, noisy altitude/vertical-speed sensors, and a
two-state Kalman filter. This is a simulation of the supplied equations, not
certified avionics.

