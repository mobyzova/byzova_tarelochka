import customtkinter as ctk
from tkinter import messagebox
import threading
import os


class RecipeRecommendationDialog:
    def __init__(self, parent, recipe_service):
        self.parent = parent
        self.recipe_service = recipe_service
        self.colors = parent.colors
        self.recommendations = []
        self.selected_ingredients = []
        self.available_ingredients_cache = []

        # Проверяем, что сервис загружен перед открытием диалога
        if not self.recipe_service or not self.recipe_service.loaded:
            error_msg = self.recipe_service.load_error if self.recipe_service else "Сервис не инициализирован"
            messagebox.showerror("Ошибка", f"Сервис рекомендаций не загружен:\n{error_msg}")
            return

        self.setup_dialog()

    def setup_dialog(self):
        self.dialog = ctk.CTkToplevel(self.parent.app)
        self.dialog.title("Подбор рецептов")
        self.dialog.geometry("1280x720")
        self.dialog.resizable(True, True)
        self.dialog.transient(self.parent.app)
        self.dialog.grab_set()
        self.dialog.configure(fg_color=self.colors["bg_primary"])

        self.dialog.lift()
        self.dialog.focus_force()

        main_container = ctk.CTkFrame(self.dialog, fg_color="transparent")
        main_container.pack(fill="both", expand=True, padx=20, pady=20)
        main_container.grid_columnconfigure(0, weight=1)
        main_container.grid_columnconfigure(1, weight=3)
        main_container.grid_rowconfigure(0, weight=1)

        left_container = ctk.CTkFrame(main_container, fg_color="transparent")
        left_container.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=0)
        left_container.grid_rowconfigure(0, weight=1)
        left_container.grid_columnconfigure(0, weight=1)

        self.left_scrollable = ctk.CTkScrollableFrame(
            left_container,
            corner_radius=25,
            fg_color=self.colors["surface"],
            border_width=1,
            border_color=self.colors["border"],
            scrollbar_button_color=self.colors["accent"],
            scrollbar_button_hover_color=self.colors["accent_dark"]
        )
        self.left_scrollable.grid(row=0, column=0, sticky="nsew")
        self.left_scrollable.grid_columnconfigure(0, weight=1)

        self.left_scrollable._scrollbar.grid_configure(padx=(0, 5))
        self.setup_search_panel(self.left_scrollable)

        right_container = ctk.CTkFrame(main_container, fg_color="transparent")
        right_container.grid(row=0, column=1, sticky="nsew", padx=(10, 0), pady=0)
        right_container.grid_rowconfigure(0, weight=1)
        right_container.grid_columnconfigure(0, weight=1)

        self.setup_results_panel(right_container)

        threading.Thread(target=self.load_all_ingredients_background, daemon=True).start()

    def setup_search_panel(self, parent):
        ctk.CTkLabel(
            parent,
            text="Параметры поиска",
            font=ctk.CTkFont(family="Arial", size=24, weight="bold"),
            text_color=self.colors["text_primary"]
        ).grid(row=0, column=0, padx=30, pady=(25, 20), sticky="w")

        calorie_frame = ctk.CTkFrame(parent, fg_color="transparent")
        calorie_frame.grid(row=1, column=0, sticky="ew", padx=30, pady=15)
        calorie_frame.grid_columnconfigure(0, weight=1)
        calorie_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            calorie_frame,
            text="Целевые калории:",
            font=ctk.CTkFont(family="Arial", size=18, weight="bold"),
            text_color=self.colors["text_primary"]
        ).grid(row=0, column=0, sticky="w")

        self.calories_var = ctk.StringVar(value="500")
        self.calories_entry = ctk.CTkEntry(
            calorie_frame,
            textvariable=self.calories_var,
            width=200,
            height=50,
            font=ctk.CTkFont(family="Arial", size=16),
            fg_color=self.colors["surface_light"],
            border_color=self.colors["border"],
            text_color=self.colors["text_primary"],
            corner_radius=12
        )
        self.calories_entry.grid(row=0, column=1, sticky="e", padx=(20, 0))

        ctk.CTkLabel(
            parent,
            text="Доступные ингредиенты:",
            font=ctk.CTkFont(family="Arial", size=18, weight="bold"),
            text_color=self.colors["text_primary"]
        ).grid(row=2, column=0, sticky="w", padx=30, pady=(20, 15))

        self.ingredient_search_var = ctk.StringVar(value="")
        self.ingredient_search = ctk.CTkEntry(
            parent,
            textvariable=self.ingredient_search_var,
            width=420,
            height=50,
            font=ctk.CTkFont(family="Arial", size=15),
            fg_color=self.colors["surface_light"],
            border_color=self.colors["border"],
            text_color=self.colors["text_primary"],
            placeholder_text="Начните вводить название ингредиента...",
            corner_radius=12
        )
        self.ingredient_search.grid(row=3, column=0, sticky="ew", padx=30, pady=(0, 15))
        self.ingredient_search.bind("<KeyRelease>", self.filter_ingredients)

        ingredients_container = ctk.CTkFrame(parent, fg_color="transparent")
        ingredients_container.grid(row=4, column=0, sticky="nsew", padx=30, pady=(0, 15))
        ingredients_container.grid_columnconfigure(0, weight=1)
        ingredients_container.grid_rowconfigure(0, weight=0)
        ingredients_container.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            ingredients_container,
            text="Нажмите для выбора:",
            font=ctk.CTkFont(family="Arial", size=14),
            text_color=self.colors["text_secondary"]
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        self.ingredients_listbox = ctk.CTkScrollableFrame(
            ingredients_container,
            height=250,
            fg_color=self.colors["bg_secondary"],
            corner_radius=15,
            scrollbar_button_color=self.colors["accent"],
            scrollbar_button_hover_color=self.colors["accent_dark"]
        )
        self.ingredients_listbox.grid(row=1, column=0, sticky="nsew")
        self.ingredients_listbox.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            parent,
            text="Выбранные ингредиенты:",
            font=ctk.CTkFont(family="Arial", size=18, weight="bold"),
            text_color=self.colors["text_primary"]
        ).grid(row=5, column=0, sticky="w", padx=30, pady=(20, 15))

        self.selected_ingredients_frame = ctk.CTkFrame(parent, fg_color="transparent")
        self.selected_ingredients_frame.grid(row=6, column=0, sticky="nsew", padx=30, pady=(0, 20))
        self.selected_ingredients_frame.grid_rowconfigure(0, weight=1)
        self.update_selected_ingredients_display()

        button_frame = ctk.CTkFrame(parent, fg_color="transparent")
        button_frame.grid(row=7, column=0, sticky="ew", padx=30, pady=(20, 25))
        button_frame.grid_columnconfigure(0, weight=1)

        self.search_btn = ctk.CTkButton(
            button_frame,
            text="Найти рецепты",
            command=self.search_recipes,
            height=55,
            font=ctk.CTkFont(family="Arial", size=18, weight="bold"),
            fg_color=self.colors["accent"],
            hover_color=self.colors["accent_dark"],
            corner_radius=15,
            text_color=self.colors["surface"]
        )
        self.search_btn.pack(fill="x", pady=(0, 12))

        self.clear_btn = ctk.CTkButton(
            button_frame,
            text="Очистить все",
            command=self.clear_search,
            height=48,
            font=ctk.CTkFont(family="Arial", size=15),
            fg_color=self.colors["surface"],
            hover_color=self.colors["primary_light"],
            text_color=self.colors["text_primary"],
            corner_radius=12,
            border_width=1,
            border_color=self.colors["border_accent"]
        )
        self.clear_btn.pack(fill="x")

        ctk.CTkFrame(parent, height=20, fg_color="transparent").grid(row=8, column=0)

    def setup_results_panel(self, parent):
        right_main = ctk.CTkFrame(parent, fg_color=self.colors["surface"], corner_radius=25)
        right_main.pack(fill="both", expand=True)
        right_main.grid_rowconfigure(0, weight=0)
        right_main.grid_rowconfigure(1, weight=1)
        right_main.grid_columnconfigure(0, weight=1)

        header_frame = ctk.CTkFrame(right_main, fg_color="transparent")
        header_frame.grid(row=0, column=0, sticky="ew", padx=30, pady=(25, 20))
        header_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header_frame,
            text="Рекомендуемые рецепты",
            font=ctk.CTkFont(family="Arial", size=26, weight="bold"),
            text_color=self.colors["text_primary"]
        ).grid(row=0, column=0, sticky="w")

        self.results_count_label = ctk.CTkLabel(
            header_frame,
            text="",
            font=ctk.CTkFont(family="Arial", size=16),
            text_color=self.colors["text_secondary"]
        )
        self.results_count_label.grid(row=0, column=1, sticky="e")

        self.results_container = ctk.CTkScrollableFrame(
            right_main,
            fg_color=self.colors["bg_secondary"],
            corner_radius=20,
            scrollbar_button_color=self.colors["accent"],
            scrollbar_button_hover_color=self.colors["accent_dark"],
            border_width=0
        )
        self.results_container.grid(row=1, column=0, sticky="nsew", padx=30, pady=(0, 25))
        self.results_container.grid_columnconfigure(0, weight=1)

        self.results_inner_frame = ctk.CTkFrame(self.results_container, fg_color="transparent")
        self.results_inner_frame.pack(fill="both", expand=True, padx=5, pady=5)
        self.results_inner_frame.grid_columnconfigure(0, weight=1)

        self.initial_message = ctk.CTkLabel(
            self.results_inner_frame,
            text="Укажите калории и выберите ингредиенты,\nчтобы найти подходящие рецепты",
            font=ctk.CTkFont(family="Arial", size=18),
            text_color=self.colors["text_primary"],
            justify="center"
        )
        self.initial_message.grid(row=0, column=0, pady=150, sticky="n")

    def load_all_ingredients_background(self):
        try:
            self.ingredient_search.configure(state="disabled",
                                             placeholder_text="Загрузка ингредиентов...")

            import time
            time.sleep(0.3)

            if self.recipe_service and self.recipe_service.loaded:
                if hasattr(self.recipe_service, 'recipes') and self.recipe_service.recipes is not None:
                    try:
                        import pandas as pd
                        from collections import Counter

                        all_ingredients_list = []
                        recipes = self.recipe_service.recipes

                        max_recipes = min(50000, len(recipes))

                        for idx, row in recipes.head(max_recipes).iterrows():
                            if 'cleaned_ingredients' in row:
                                all_ingredients_list.extend(row['cleaned_ingredients'])

                        ingredient_counter = Counter(all_ingredients_list)
                        sorted_ingredients = ingredient_counter.most_common()

                        self.available_ingredients_cache = [
                            {'name': name, 'count': count}
                            for name, count in sorted_ingredients
                        ]

                    except Exception as e:
                        print(f"Ошибка при загрузке ингредиентов: {e}")
                        ingredients = self.recipe_service.get_available_ingredients(top_n=2000)
                        self.available_ingredients_cache = ingredients
                else:
                    ingredients = self.recipe_service.get_available_ingredients(top_n=5000)
                    self.available_ingredients_cache = ingredients

                self.dialog.after(0, self.update_ingredients_list)
                self.dialog.after(0, lambda: self.ingredient_search.configure(
                    state="normal",
                    placeholder_text=f"Введите ингредиент ({len(self.available_ingredients_cache)} доступно)..."
                ))

        except Exception as e:
            import traceback
            traceback.print_exc()

            self.dialog.after(0, lambda: self.ingredient_search.configure(
                state="normal",
                placeholder_text="Ошибка загрузки ингредиентов"
            ))

    def filter_ingredients(self, event=None):
        search_text = self.ingredient_search_var.get()
        self.update_ingredients_list(search_text)

    def update_ingredients_list(self, search_text=""):
        for widget in self.ingredients_listbox.winfo_children():
            widget.destroy()

        if not self.available_ingredients_cache:
            ctk.CTkLabel(
                self.ingredients_listbox,
                text="Ингредиенты не загружены",
                font=ctk.CTkFont(family="Arial", size=14),
                text_color=self.colors["text_secondary"]
            ).pack(pady=30)
            return

        filtered_ingredients = self.available_ingredients_cache
        if search_text:
            search_text = search_text.lower().strip()
            if search_text:
                filtered_ingredients = [
                    ing for ing in self.available_ingredients_cache
                    if search_text in ing['name'].lower()
                ]

        if not filtered_ingredients:
            ctk.CTkLabel(
                self.ingredients_listbox,
                text=f"По запросу '{search_text}' ничего не найдено",
                font=ctk.CTkFont(family="Arial", size=14),
                text_color=self.colors["text_secondary"]
            ).pack(pady=30)
            return

        if search_text:
            count_label = ctk.CTkLabel(
                self.ingredients_listbox,
                text=f"Найдено: {len(filtered_ingredients)} ингредиентов",
                font=ctk.CTkFont(family="Arial", size=12),
                text_color=self.colors["text_secondary"]
            )
            count_label.pack(pady=(10, 5))

        for ingredient in filtered_ingredients[:150]:
            ing_frame = ctk.CTkFrame(
                self.ingredients_listbox,
                height=44,
                fg_color="transparent"
            )
            ing_frame.pack(fill="x", pady=1)
            ing_frame.pack_propagate(False)

            ing_name = ingredient['name'].title()
            ing_count = ingredient['count']

            btn_text = f"• {ing_name}"
            if ing_count > 1:
                btn_text += f" ({ing_count})"

            btn = ctk.CTkButton(
                ing_frame,
                text=btn_text,
                command=lambda i=ingredient['name']: self.toggle_ingredient(i),
                font=ctk.CTkFont(family="Arial", size=14),
                fg_color=self.colors["surface_light"],
                hover_color=self.colors["primary_light"],
                text_color=self.colors["text_primary"],
                height=40,
                corner_radius=10,
                anchor="w",
                border_width=0
            )
            btn.pack(fill="x", padx=3, pady=2)

    def toggle_ingredient(self, ingredient_name):
        if ingredient_name in self.selected_ingredients:
            self.selected_ingredients.remove(ingredient_name)
        else:
            self.selected_ingredients.append(ingredient_name)

        self.update_selected_ingredients_display()

    def update_selected_ingredients_display(self):
        for widget in self.selected_ingredients_frame.winfo_children():
            widget.destroy()

        if not self.selected_ingredients:
            ctk.CTkLabel(
                self.selected_ingredients_frame,
                text="Нет выбранных ингредиентов\nДобавьте ингредиенты из списка выше",
                font=ctk.CTkFont(family="Arial", size=13),
                text_color=self.colors["text_secondary"],
                justify="center"
            ).pack(pady=15)
            return

        scroll_frame = ctk.CTkScrollableFrame(
            self.selected_ingredients_frame,
            height=110,
            fg_color=self.colors["bg_secondary"],
            corner_radius=10,
            scrollbar_button_color=self.colors["accent"],
            scrollbar_button_hover_color=self.colors["accent_dark"]
        )
        scroll_frame.pack(fill="both", expand=True)
        scroll_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            scroll_frame,
            text=f"Выбрано: {len(self.selected_ingredients)} ингредиентов",
            font=ctk.CTkFont(family="Arial", size=13, weight="bold"),
            text_color=self.colors["text_primary"]
        ).pack(pady=(8, 5))

        for i, ingredient in enumerate(self.selected_ingredients):
            ing_frame = ctk.CTkFrame(
                scroll_frame,
                height=36,
                fg_color=self.colors["surface_light"],
                corner_radius=8
            )
            ing_frame.pack(fill="x", pady=2, padx=5)
            ing_frame.pack_propagate(False)

            ctk.CTkLabel(
                ing_frame,
                text=f"{i + 1}. {ingredient}",
                font=ctk.CTkFont(family="Arial", size=13),
                text_color=self.colors["text_primary"]
            ).pack(side="left", padx=12, pady=7)

            ctk.CTkButton(
                ing_frame,
                text="×",
                command=lambda ing=ingredient: self.toggle_ingredient(ing),
                width=30,
                height=30,
                font=ctk.CTkFont(family="Arial", size=16, weight="bold"),
                fg_color=self.colors["accent_dark"],
                hover_color="#FF4D7A",
                corner_radius=15,
                text_color=self.colors["surface"]
            ).pack(side="right", padx=6, pady=6)

    def clear_search(self):
        self.calories_var.set("500")
        self.selected_ingredients.clear()
        self.update_selected_ingredients_display()
        self.clear_results()

    def clear_results(self):
        for widget in self.results_inner_frame.winfo_children():
            widget.destroy()

        self.initial_message = ctk.CTkLabel(
            self.results_inner_frame,
            text="Укажите калории и выберите ингредиенты,\nчтобы найти подходящие рецепты",
            font=ctk.CTkFont(family="Arial", size=18),
            text_color=self.colors["text_primary"],
            justify="center"
        )
        self.initial_message.grid(row=0, column=0, pady=150, sticky="n")
        self.results_count_label.configure(text="")

    def search_recipes(self):
        try:
            try:
                target_calories = int(self.calories_var.get())
                if target_calories <= 0 or target_calories > 10000:
                    messagebox.showerror("Ошибка", "Введите корректное число калорий (1-10000)")
                    return
            except ValueError:
                messagebox.showerror("Ошибка", "Введите корректное число калорий")
                return

            for widget in self.results_inner_frame.winfo_children():
                widget.destroy()

            loading_label = ctk.CTkLabel(
                self.results_inner_frame,
                text="Ищем рецепты...\nПожалуйста, подождите",
                font=ctk.CTkFont(family="Arial", size=16),
                text_color=self.colors["text_primary"],
                justify="center"
            )
            loading_label.grid(row=0, column=0, pady=150, sticky="n")

            threading.Thread(
                target=self.perform_search,
                args=(target_calories,),
                daemon=True
            ).start()

        except Exception as e:
            messagebox.showerror("Ошибка", f"Ошибка при поиске: {str(e)}")

    def perform_search(self, target_calories):
        try:
            if self.selected_ingredients:
                recommendations = self.recipe_service.get_hybrid_recommendations(
                    target_calories=target_calories,
                    ingredients=self.selected_ingredients,
                    max_results=25
                )
            else:
                recommendations = self.recipe_service.get_recommendations_by_calories(
                    target_calories=target_calories,
                    max_results=25
                )

            self.dialog.after(0, self.display_results, recommendations)

        except Exception as e:
            import traceback
            traceback.print_exc()
            self.dialog.after(0, self.show_search_error, str(e))

    def display_results(self, recommendations):
        for widget in self.results_inner_frame.winfo_children():
            widget.destroy()

        if not recommendations:
            ctk.CTkLabel(
                self.results_inner_frame,
                text="Рецепты не найдены\n\nПопробуйте:\n• Изменить количество калорий\n• Добавить или убрать ингредиенты\n• Уменьшить строгость поиска",
                font=ctk.CTkFont(family="Arial", size=16),
                text_color=self.colors["text_primary"],
                justify="center"
            ).grid(row=0, column=0, pady=150, sticky="n")
            self.results_count_label.configure(text="Найдено: 0")
            return

        self.recommendations = recommendations
        self.results_count_label.configure(text=f"Найдено: {len(recommendations)}")

        for i, recipe in enumerate(recommendations):
            self.create_recipe_card(recipe, i)

    def create_recipe_card(self, recipe, index):
        card = ctk.CTkFrame(
            self.results_inner_frame,
            corner_radius=20,
            fg_color=self.colors["surface"],
            border_width=2,
            border_color=self.colors["border_accent"]
        )
        card.grid(row=index, column=0, sticky="ew", pady=12, padx=5)
        card.grid_columnconfigure(0, weight=1)

        content_frame = ctk.CTkFrame(card, fg_color="transparent")
        content_frame.pack(fill="both", expand=True, padx=25, pady=22)
        content_frame.grid_columnconfigure(0, weight=1)
        content_frame.grid_rowconfigure(0, weight=0)
        content_frame.grid_rowconfigure(1, weight=0)
        content_frame.grid_rowconfigure(2, weight=0)
        content_frame.grid_rowconfigure(3, weight=0)

        top_frame = ctk.CTkFrame(content_frame, fg_color="transparent")
        top_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        top_frame.grid_columnconfigure(0, weight=1)

        name_label = ctk.CTkLabel(
            top_frame,
            text=f"{recipe['name']}",
            font=ctk.CTkFont(family="Arial", size=19, weight="bold"),
            text_color=self.colors["accent_dark"],
            anchor="w",
            wraplength=650
        )
        name_label.grid(row=0, column=0, sticky="w")

        calorie_label = ctk.CTkLabel(
            top_frame,
            text=f"{recipe['calories']:.0f} ккал",
            font=ctk.CTkFont(family="Arial", size=17, weight="bold"),
            text_color=self.colors["accent"]
        )
        calorie_label.grid(row=0, column=1, sticky="e")

        middle_frame = ctk.CTkFrame(content_frame, fg_color="transparent")
        middle_frame.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        middle_frame.grid_columnconfigure(0, weight=1)

        macros_text = ""
        if 'protein' in recipe:
            macros_text += f"🥚 {recipe['protein']:.1f}г белков"
        if 'fat' in recipe:
            macros_text += f"  🥑 {recipe['fat']:.1f}г жиров"
        if 'carbs' in recipe:
            macros_text += f"  🍚 {recipe['carbs']:.1f}г углеводов"

        if macros_text:
            macros_frame = ctk.CTkFrame(middle_frame, fg_color="transparent")
            macros_frame.grid(row=0, column=0, sticky="w", pady=(0, 8))

            ctk.CTkLabel(
                macros_frame,
                text=macros_text,
                font=ctk.CTkFont(family="Arial", size=14),
                text_color=self.colors["text_primary"]
            ).pack(side="left")

        if 'match_percentage' in recipe:
            match_frame = ctk.CTkFrame(middle_frame, fg_color="transparent")
            match_frame.grid(row=1, column=0, sticky="w", pady=(0, 8))

            match_color = self.get_match_color(recipe['match_percentage'])
            match_emoji = "🟢" if recipe['match_percentage'] >= 70 else "🟡" if recipe['match_percentage'] >= 40 else "🔴"
            match_text = f"{match_emoji} Совпадение: {recipe['match_percentage']:.1f}%"

            ctk.CTkLabel(
                match_frame,
                text=match_text,
                font=ctk.CTkFont(family="Arial", size=14, weight="bold"),
                text_color=match_color
            ).pack(side="left")

            if 'total_ingredients' in recipe and 'ingredient_overlap' in recipe:
                overlap_text = f"({recipe['ingredient_overlap']} из {recipe['total_ingredients']} ингредиентов)"
                ctk.CTkLabel(
                    match_frame,
                    text=overlap_text,
                    font=ctk.CTkFont(family="Arial", size=13),
                    text_color=self.colors["text_secondary"]
                ).pack(side="left", padx=(8, 0))

        bottom_frame = ctk.CTkFrame(content_frame, fg_color="transparent")
        bottom_frame.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        bottom_frame.grid_columnconfigure(0, weight=1)

        if 'minutes' in recipe and recipe['minutes'] > 0:
            time_frame = ctk.CTkFrame(bottom_frame, fg_color="transparent")
            time_frame.grid(row=0, column=0, sticky="w", pady=(0, 6))

            ctk.CTkLabel(
                time_frame,
                text=f"⏱️ Время приготовления: {recipe['minutes']} минут",
                font=ctk.CTkFont(family="Arial", size=13),
                text_color=self.colors["text_primary"]
            ).pack(side="left")

        if 'ingredients' in recipe and recipe['ingredients']:
            ing_frame = ctk.CTkFrame(bottom_frame, fg_color="transparent")
            ing_frame.grid(row=1, column=0, sticky="w", pady=(0, 6))

            short_ingredients = recipe['ingredients'][:6]
            ing_text = "Ингредиенты: " + ", ".join(short_ingredients)
            if len(recipe['ingredients']) > 6:
                ing_text += "..."

            ctk.CTkLabel(
                ing_frame,
                text=ing_text,
                font=ctk.CTkFont(family="Arial", size=13),
                text_color=self.colors["text_secondary"],
                wraplength=700,
                justify="left"
            ).pack(side="left")

        button_frame = ctk.CTkFrame(content_frame, fg_color="transparent")
        button_frame.grid(row=3, column=0, sticky="ew", pady=(10, 0))

        details_btn = ctk.CTkButton(
            button_frame,
            text="Подробнее о рецепте",
            command=lambda r=recipe: self.show_recipe_details(r),
            height=40,
            font=ctk.CTkFont(family="Arial", size=14),
            fg_color=self.colors["primary"],
            hover_color=self.colors["accent"],
            corner_radius=10,
            text_color=self.colors["surface"]
        )
        details_btn.pack(side="left")

    def get_match_color(self, percentage):
        if percentage >= 70:
            return "#4CAF50"
        elif percentage >= 40:
            return "#FF9800"
        else:
            return "#F44336"

    def show_search_error(self, error_msg):
        for widget in self.results_inner_frame.winfo_children():
            widget.destroy()

        ctk.CTkLabel(
            self.results_inner_frame,
            text=f"Ошибка поиска:\n{error_msg}",
            font=ctk.CTkFont(family="Arial", size=16),
            text_color=self.colors["accent_dark"],
            justify="center"
        ).grid(row=0, column=0, pady=150, sticky="n")
        self.results_count_label.configure(text="Ошибка")

    def show_recipe_details(self, recipe):
        details_window = ctk.CTkToplevel(self.dialog)
        details_window.title(f"Детали рецепта: {recipe['name']}")
        details_window.geometry("900x700")
        details_window.resizable(False, False)
        details_window.configure(fg_color=self.colors["bg_primary"])

        header_frame = ctk.CTkFrame(
            details_window,
            height=120,
            corner_radius=0,
            fg_color=self.colors["surface"],
            border_width=0
        )
        header_frame.pack(fill="x", padx=0, pady=(0, 2))
        header_frame.pack_propagate(False)

        ctk.CTkLabel(
            header_frame,
            text=recipe['name'],
            font=ctk.CTkFont(family="Arial", size=26, weight="bold"),
            text_color=self.colors["accent_dark"],
            wraplength=800
        ).grid(row=0, column=0, padx=40, pady=(30, 10), sticky="w")

        info_frame = ctk.CTkFrame(header_frame, fg_color="transparent")
        info_frame.grid(row=1, column=0, padx=40, pady=(0, 30), sticky="w")

        ctk.CTkLabel(
            info_frame,
            text=f"{recipe['calories']:.0f} калорий",
            font=ctk.CTkFont(family="Arial", size=16, weight="bold"),
            text_color=self.colors["accent"]
        ).pack(side="left", padx=(0, 30))

        if 'minutes' in recipe and recipe['minutes'] > 0:
            ctk.CTkLabel(
                info_frame,
                text=f"{recipe['minutes']} минут",
                font=ctk.CTkFont(family="Arial", size=16),
                text_color=self.colors["text_primary"]
            ).pack(side="left")

        content_frame = ctk.CTkScrollableFrame(
            details_window,
            fg_color="transparent"
        )
        content_frame.pack(fill="both", expand=True, padx=40, pady=30)
        content_frame.grid_columnconfigure(0, weight=1)

        nutrition_card = ctk.CTkFrame(
            content_frame,
            corner_radius=20,
            fg_color=self.colors["surface"],
            border_width=1,
            border_color=self.colors["border"]
        )
        nutrition_card.grid(row=0, column=0, sticky="ew", padx=0, pady=(0, 25))
        nutrition_card.grid_columnconfigure((0, 1, 2, 3, 4), weight=1)

        ctk.CTkLabel(
            nutrition_card,
            text="Питательная ценность",
            font=ctk.CTkFont(family="Arial", size=20, weight="bold"),
            text_color=self.colors["text_primary"]
        ).grid(row=0, column=0, columnspan=5, padx=35, pady=(25, 20), sticky="w")

        calorie_frame = ctk.CTkFrame(nutrition_card, fg_color="transparent")
        calorie_frame.grid(row=1, column=0, padx=15, pady=(0, 25))
        ctk.CTkLabel(
            calorie_frame,
            text="Калории",
            font=ctk.CTkFont(family="Arial", size=15),
            text_color=self.colors["text_secondary"]
        ).pack()
        ctk.CTkLabel(
            calorie_frame,
            text=f"{recipe['calories']:.0f}",
            font=ctk.CTkFont(family="Arial", size=24, weight="bold"),
            text_color=self.colors["accent_dark"]
        ).pack()

        if 'protein' in recipe:
            protein_frame = ctk.CTkFrame(nutrition_card, fg_color="transparent")
            protein_frame.grid(row=1, column=1, padx=15, pady=(0, 25))
            ctk.CTkLabel(
                protein_frame,
                text="Белки",
                font=ctk.CTkFont(family="Arial", size=15),
                text_color=self.colors["text_secondary"]
            ).pack()
            ctk.CTkLabel(
                protein_frame,
                text=f"{recipe['protein']:.1f}г",
                font=ctk.CTkFont(family="Arial", size=24, weight="bold"),
                text_color=self.colors["accent_dark"]
            ).pack()

        if 'fat' in recipe:
            fat_frame = ctk.CTkFrame(nutrition_card, fg_color="transparent")
            fat_frame.grid(row=1, column=2, padx=15, pady=(0, 25))
            ctk.CTkLabel(
                fat_frame,
                text="Жиры",
                font=ctk.CTkFont(family="Arial", size=15),
                text_color=self.colors["text_secondary"]
            ).pack()
            ctk.CTkLabel(
                fat_frame,
                text=f"{recipe['fat']:.1f}г",
                font=ctk.CTkFont(family="Arial", size=24, weight="bold"),
                text_color=self.colors["accent_dark"]
            ).pack()

        if 'carbs' in recipe:
            carbs_frame = ctk.CTkFrame(nutrition_card, fg_color="transparent")
            carbs_frame.grid(row=1, column=3, padx=15, pady=(0, 25))
            ctk.CTkLabel(
                carbs_frame,
                text="Углеводы",
                font=ctk.CTkFont(family="Arial", size=15),
                text_color=self.colors["text_secondary"]
            ).pack()
            ctk.CTkLabel(
                carbs_frame,
                text=f"{recipe['carbs']:.1f}г",
                font=ctk.CTkFont(family="Arial", size=24, weight="bold"),
                text_color=self.colors["accent_dark"]
            ).pack()

        if 'match_percentage' in recipe:
            match_frame = ctk.CTkFrame(nutrition_card, fg_color="transparent")
            match_frame.grid(row=1, column=4, padx=15, pady=(0, 25))
            ctk.CTkLabel(
                match_frame,
                text="Совпадение",
                font=ctk.CTkFont(family="Arial", size=15),
                text_color=self.colors["text_secondary"]
            ).pack()

            match_color = self.get_match_color(recipe['match_percentage'])
            ctk.CTkLabel(
                match_frame,
                text=f"{recipe['match_percentage']:.1f}%",
                font=ctk.CTkFont(family="Arial", size=24, weight="bold"),
                text_color=match_color
            ).pack()

        ingredients_card = ctk.CTkFrame(
            content_frame,
            corner_radius=20,
            fg_color=self.colors["surface"],
            border_width=1,
            border_color=self.colors["border"]
        )
        ingredients_card.grid(row=1, column=0, sticky="ew", padx=0, pady=(0, 25))

        ctk.CTkLabel(
            ingredients_card,
            text="Ингредиенты",
            font=ctk.CTkFont(family="Arial", size=20, weight="bold"),
            text_color=self.colors["text_primary"]
        ).grid(row=0, column=0, padx=35, pady=(25, 20), sticky="w")

        if 'ingredients' in recipe and recipe['ingredients']:
            ingredients_text = ""
            for i, ing in enumerate(recipe['ingredients'], 1):
                ingredients_text += f"{i}. {ing}\n"

            ing_text_widget = ctk.CTkTextbox(
                ingredients_card,
                font=ctk.CTkFont(family="Arial", size=14),
                fg_color=self.colors["bg_secondary"],
                text_color=self.colors["text_primary"],
                border_width=1,
                border_color=self.colors["border"],
                corner_radius=15,
                height=200,
                wrap="word"
            )
            ing_text_widget.grid(row=1, column=0, sticky="nsew", padx=35, pady=(0, 25))
            ing_text_widget.insert("1.0", ingredients_text)
            ing_text_widget.configure(state="disabled")
        else:
            ctk.CTkLabel(
                ingredients_card,
                text="Информация об ингредиентах отсутствует",
                font=ctk.CTkFont(family="Arial", size=14),
                text_color=self.colors["text_secondary"]
            ).grid(row=1, column=0, padx=35, pady=(0, 25), sticky="w")

        button_frame = ctk.CTkFrame(content_frame, fg_color="transparent")
        button_frame.grid(row=2, column=0, sticky="ew", padx=0, pady=(0, 20))

        ctk.CTkButton(
            button_frame,
            text="Закрыть",
            command=details_window.destroy,
            height=50,
            font=ctk.CTkFont(family="Arial", size=16),
            fg_color=self.colors["surface"],
            hover_color=self.colors["primary_light"],
            text_color=self.colors["text_primary"],
            corner_radius=12,
            border_width=1,
            border_color=self.colors["border_accent"]
        ).pack(fill="x")