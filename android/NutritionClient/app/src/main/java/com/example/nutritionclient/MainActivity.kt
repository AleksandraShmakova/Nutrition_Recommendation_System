package com.example.nutritionclient

import android.os.Bundle
import android.widget.*
import androidx.appcompat.app.AppCompatActivity
import okhttp3.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.io.IOException

class MainActivity : AppCompatActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        val etAge = findViewById<EditText>(R.id.etAge)
        val etHeight = findViewById<EditText>(R.id.etHeight)
        val etWeight = findViewById<EditText>(R.id.etWeight)
        val spinnerGender = findViewById<Spinner>(R.id.spinnerGender)
        val spinnerRace = findViewById<Spinner>(R.id.spinnerRace)
        val spinnerGoal = findViewById<Spinner>(R.id.spinnerGoal)
        val switchDiabetes = findViewById<Switch>(R.id.switchDiabetes)
        val cbGluten = findViewById<CheckBox>(R.id.cbGluten)
        val cbLactose = findViewById<CheckBox>(R.id.cbLactose)
        val cbNuts = findViewById<CheckBox>(R.id.cbNuts)
        val btnGenerate = findViewById<Button>(R.id.btnGenerate)
        val tvResult = findViewById<TextView>(R.id.tvResult)

        val client = OkHttpClient()

        btnGenerate.setOnClickListener {
            val age = etAge.text.toString().toIntOrNull() ?: 30
            val height = etHeight.text.toString().toDoubleOrNull() ?: 170.0
            val weight = etWeight.text.toString().toDoubleOrNull() ?: 80.0
            val gender = spinnerGender.selectedItem.toString()
            val race = spinnerRace.selectedItem.toString()
            val goal = spinnerGoal.selectedItem.toString()
            val hasDiabetes = switchDiabetes.isChecked

            val allergies = mutableListOf<String>()
            if (cbGluten.isChecked) allergies.add("Глютен")
            if (cbLactose.isChecked) allergies.add("Лактоза")
            if (cbNuts.isChecked) allergies.add("Орехи")

            // Формируем JSON-массив аллергий
            val allergiesJson = allergies.joinToString(",") { "\"$it\"" }

            val json = """
                {
                  "age": $age,
                  "height_cm": $height,
                  "weight_kg": $weight,
                  "gender": "$gender",
                  "race": "$race",
                  "goal": "$goal",
                  "has_diabetes": $hasDiabetes,
                  "allergies": [$allergiesJson]
                }
            """.trimIndent()

            val requestBody = json.toRequestBody("application/json".toMediaType())
            val request = Request.Builder()
                .url("http://10.0.2.2:8000/api/generate_ration")
                .post(requestBody)
                .build()

            tvResult.text = "Загрузка..."

            client.newCall(request).enqueue(object : Callback {
                override fun onFailure(call: Call, e: IOException) {
                    runOnUiThread { tvResult.text = "Ошибка: ${e.message}" }
                }

                override fun onResponse(call: Call, response: Response) {
                    val responseBody = response.body?.string() ?: "Пустой ответ"
                    runOnUiThread {
                        if (response.isSuccessful) {
                            try {
                                val jsonObject = JSONObject(responseBody)
                                val calories = jsonObject.getDouble("target_calories")
                                val dietType = jsonObject.getString("diet_type")
                                val recipesArray = jsonObject.getJSONArray("recipes")

                                val sb = StringBuilder()
                                sb.append("Калории: $calories ккал\n")
                                sb.append("Тип рациона: $dietType\n\n")
                                sb.append("Рецепты:\n")
                                for (i in 0 until recipesArray.length()) {
                                    val recipe = recipesArray.getJSONObject(i)
                                    sb.append("- ${recipe.getString("title")}\n")
                                }
                                tvResult.text = sb.toString()
                            } catch (e: Exception) {
                                tvResult.text = responseBody
                            }
                        } else {
                            tvResult.text = "Ошибка сервера: $responseBody"
                        }
                    }
                }
            })
        }
    }
}