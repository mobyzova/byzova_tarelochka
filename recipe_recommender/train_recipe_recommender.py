import os
import sys
import importlib.util

os.environ['CUDA_VISIBLE_DEVICES'] = '-1'
import tensorflow as tf

os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'

sys.path.append(os.path.dirname(os.path.abspath(__file__)))


def import_module_from_file(module_name, file_path):
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


try:
    recipe_loader = import_module_from_file('recipe_loader', 'recipe_loader.py')
    RecipeDataLoader = recipe_loader.RecipeDataLoader

    recipe_recommender = import_module_from_file('recipe_recommender', 'recipe_recommender.py')
    RecipeRecommender = recipe_recommender.RecipeRecommender

except Exception as e:
    try:
        from recipe_loader import RecipeDataLoader
        from recipe_recommender import RecipeRecommender
    except ImportError as ie:
        sys.exit(1)


def main():
    DATA_PATH = './recipe_data'
    SAVE_PATH = './models'

    os.makedirs(SAVE_PATH, exist_ok=True)

    RECIPES_FILE = 'RAW_recipes.csv'

    if not os.path.exists(os.path.join(DATA_PATH, RECIPES_FILE)):
        print(f"Файл {RECIPES_FILE} не найден")
        return

    loader = RecipeDataLoader(data_path=DATA_PATH)

    if not loader.load_preprocessed_data():
        try:
            recipes_df = loader.load_and_preprocess(recipes_file=RECIPES_FILE)

            if recipes_df is not None and len(recipes_df) > 0:
                loader.save_preprocessed_data()
            else:
                return

        except Exception as e:
            return
    else:
        recipes_df = loader.recipes

    if recipes_df is None or len(recipes_df) < 100:
        return

    if 'ingredient_vector' in recipes_df.columns:
        sample_vector = recipes_df['ingredient_vector'].iloc[0]
        num_ingredients = len(sample_vector)
    else:
        return

    if len(recipes_df) > 20000:
        recipes_df_sample = recipes_df.sample(n=20000, random_state=42)
    else:
        recipes_df_sample = recipes_df

    try:
        recommender = RecipeRecommender(
            embedding_dim=128,
            num_ingredients=num_ingredients
        )

        recommender.build_hybrid_model()

        recommender.recipes = recipes_df
        recommender.ingredient_mlb = loader.ingredient_mlb

        history = recommender.train(
            recipes_df=recipes_df_sample,
            epochs=15,
            batch_size=64,
            validation_split=0.15
        )

        validation_sample = recipes_df.sample(n=min(5000, len(recipes_df)), random_state=42)
        recommender.evaluate_model(validation_sample)

        recommender.save_model(SAVE_PATH)

        import pickle
        import gc

        essential_data = {
            'num_ingredients': num_ingredients,
            'total_recipes': len(recipes_df),
            'top_ingredients': loader.top_ingredients[:50].tolist() if hasattr(loader, 'top_ingredients') else []
        }

        with open(os.path.join(SAVE_PATH, 'model_info.pkl'), 'wb') as f:
            pickle.dump(essential_data, f)

        del recipes_df_sample
        del validation_sample
        gc.collect()

        # Вывод информации о созданных файлах
        print("\nСозданные файлы:")
        print("-" * 40)
        if os.path.exists(SAVE_PATH):
            for file in sorted(os.listdir(SAVE_PATH)):
                file_path = os.path.join(SAVE_PATH, file)
                size_kb = os.path.getsize(file_path) / 1024
                print(f"{file}: {size_kb:.1f} KB")

        if os.path.exists('./preprocessed'):
            print("\nФайлы препроцессинга:")
            print("-" * 40)
            for file in sorted(os.listdir('./preprocessed')):
                file_path = os.path.join('./preprocessed', file)
                size_kb = os.path.getsize(file_path) / 1024
                print(f"{file}: {size_kb:.1f} KB")

    except Exception as e:
        print(f"Ошибка при обучении: {e}")

    finally:
        import gc
        gc.collect()

        try:
            tf.keras.backend.clear_session()
        except:
            pass


if __name__ == "__main__":
    main()