# Evacuation routing: core and benchmark

Windows:
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    python -m pytest
    python bench.py

Outputs go to results/<timestamp>/.

Assumptions to review: 4-neighbour movement; stair cost 3; edge hazard = max of its two tiles;
exit zone 3 edges; failed exits are not destinations and add no zone penalty; weights 1 each so both
hazard-aware models have a cost multiplier of at most 5; hazards are static spreads, not fire physics.
Freeze these before the final run.

## Demo
    uvicorn api:app --port 8000
    cd flutter_app
    flutter create --platforms=android,web .
    flutter pub get
    flutter run                       (Android emulator)
    flutter run -d chrome --dart-define=API=http://localhost:8000

If Android blocks plain HTTP, add android:usesCleartextTraffic="true" to <application> in
android/app/src/main/AndroidManifest.xml, and the INTERNET permission for release builds.
