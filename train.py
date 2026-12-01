import pandas as pd
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LogisticRegression
import os

dataset_file = 'Cross_Domain_Dataset.csv' if os.path.exists('Cross_Domain_Dataset.csv') else 'dataset.csv'

if not os.path.exists(dataset_file):
    print(f"error dataset!")
else:
    print(f"{dataset_file} is available...")
    df = pd.read_csv(dataset_file, encoding='latin-1')

    if len(df.columns) >= 2:
        df = df.sample(n=min(10000, len(df)), random_state=42)
        
        X = df.iloc[:, -1].astype(str)  
        y = df.iloc[:, 0].astype(str) 

        vectorizer = TfidfVectorizer(max_features=5000, stop_words='english')
        X_transformed = vectorizer.fit_transform(X)

        X_train, X_test, y_train, y_test = train_test_split(X_transformed, y, test_size=0.2, random_state=42)
        model = LogisticRegression(max_iter=1000)
        model.fit(X_train, y_train)

        joblib.dump(model, 'sentiment_model.pkl')
        joblib.dump(vectorizer, 'vectorizer.pkl')

        print("\n successfully trained and saved the model and vectorizer.")