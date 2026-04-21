import pandas as pd


def get_datasets():
    print("Loading dataset...")
    df = pd.read_parquet("hf://datasets/ares1123/celebrity_dataset/data/train-00000-of-00001.parquet")
    # Shuffle the dataset and take the top 1000 entries for testing
    df = df.sample(frac=1).reset_index(drop=True).head(1000)
    images = df["image"].tolist()
    for image in images:
        file_name = image["path"]
        with open(f"images/{file_name}", "wb") as f:
            f.write(image["bytes"])

    return df

if __name__ == "__main__":
    get_datasets()