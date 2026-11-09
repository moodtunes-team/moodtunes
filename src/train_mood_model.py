import pandas as pd
import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, classification_report

df = pd.read_csv("data/tracks_labeled.csv")

# valence and energy are excluded: they define the labels
FEATURES = ["danceability", "loudness", "mode", "speechiness", "acousticness",
            "instrumentalness", "liveness", "tempo", "key", "time_signature"]

X = df[FEATURES]
y = df["mood"]

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y)

model = RandomForestClassifier(
    n_estimators=200, max_depth=20, min_samples_leaf=5,
    class_weight="balanced", n_jobs=-1, random_state=42)
model.fit(X_train, y_train)

pred = model.predict(X_test)
print(f"Accuracy: {accuracy_score(y_test, pred):.3f}\n")
print(classification_report(y_test, pred))

print("Feature importance:")
imp = pd.Series(model.feature_importances_, index=FEATURES).sort_values(ascending=False)
print(imp.round(3))

joblib.dump({"model": model, "features": FEATURES}, "models/mood_classifier.joblib")
print("\nSaved: models/mood_classifier.joblib")

