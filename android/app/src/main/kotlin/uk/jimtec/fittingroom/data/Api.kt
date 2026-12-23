package uk.jimtec.fittingroom.data

import java.io.IOException
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.add
import okhttp3.FormBody
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody

class ApiException(message: String, val status: Int = 0) : IOException(message)

val json = Json { ignoreUnknownKeys = true; explicitNulls = false; coerceInputValues = true }

/** Talks to one FittingRoom server, trusting only its pinned certificate. */
class Api(val base: String, fingerprint: String, private val token: () -> String?) {
    val client: OkHttpClient = Pinning.pinned(OkHttpClient.Builder(), fingerprint)
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(120, TimeUnit.SECONDS)
        .writeTimeout(120, TimeUnit.SECONDS)
        .addInterceptor { chain ->
            val t = token()
            val req = if (t != null) chain.request().newBuilder().header("Authorization", "Bearer $t").build() else chain.request()
            chain.proceed(req)
        }
        .build()

    fun imageUrl(name: String) = "$base/img/$name"

    private suspend fun call(path: String, method: String = "GET", body: RequestBody? = null): String =
        withContext(Dispatchers.IO) {
            val req = Request.Builder().url(base + path).method(method, body).build()
            client.newCall(req).execute().use { r ->
                val text = r.body.string()
                if (!r.isSuccessful) {
                    val msg = runCatching {
                        val o = json.parseToJsonElement(text).jsonObject
                        (o["detail"] ?: o["error"])?.jsonPrimitive?.content
                    }.getOrNull()
                    throw ApiException(msg ?: "The server answered ${r.code}.", r.code)
                }
                text
            }
        }

    private val jsonType = "application/json".toMediaType()
    private fun JsonObject.body() = toString().toRequestBody(jsonType)

    suspend fun login(passcode: String): String {
        val r = call("/api/login", "POST", FormBody.Builder().add("passcode", passcode).build())
        return json.parseToJsonElement(r).jsonObject["token"]!!.jsonPrimitive.content
    }

    suspend fun items(): List<Item> = json.decodeFromString(call("/api/items"))
    suspend fun photos(): List<Photo> = json.decodeFromString(call("/api/photos"))
    suspend fun looks(saved: Boolean): List<Look> = json.decodeFromString(call("/api/looks?saved=${if (saved) 1 else 0}"))
    suspend fun job(id: String): Job = json.decodeFromString(call("/api/jobs/$id"))

    suspend fun latestLook(photo: Int, items: List<Int>): Look? {
        val o = json.parseToJsonElement(call("/api/looks/latest?photo_id=$photo&items=${items.joinToString(",")}")).jsonObject
        return o["look"]?.takeIf { it is JsonObject }?.let { json.decodeFromJsonElement(Look.serializer(), it) }
    }

    /** Either a finished look, or a job to wait for. */
    suspend fun tryOn(photo: Int, items: List<Int>, seed: Int?): Pair<Look?, String?> {
        val body = buildJsonObject {
            put("photo_id", photo)
            putJsonArray("items") { items.forEach { add(it) } }
            if (seed != null) put("seed", seed)
        }
        val o = json.parseToJsonElement(call("/api/tryon", "POST", body.body())).jsonObject
        val look = o["look"]?.let { json.decodeFromJsonElement(Look.serializer(), it) }
        return look to o["job"]?.jsonPrimitive?.content
    }

    suspend fun saveLook(id: Int, saved: Boolean) {
        call("/api/looks/$id", "PATCH", buildJsonObject { put("saved", saved) }.body())
    }
    suspend fun deleteLook(id: Int) { call("/api/looks/$id", "DELETE") }

    private fun jpeg(bytes: ByteArray) = bytes.toRequestBody("image/jpeg".toMediaType())

    suspend fun addPhoto(bytes: ByteArray): String {
        val body = MultipartBody.Builder().setType(MultipartBody.FORM).addFormDataPart("file", "me.jpg", jpeg(bytes)).build()
        return json.parseToJsonElement(call("/api/photos", "POST", body)).jsonObject["job"]!!.jsonPrimitive.content
    }
    suspend fun deletePhoto(id: Int) { call("/api/photos/$id", "DELETE") }

    suspend fun previewItem(bytes: ByteArray, guide: List<Float>?): Preview {
        val b = MultipartBody.Builder().setType(MultipartBody.FORM).addFormDataPart("file", "item.jpg", jpeg(bytes))
        if (guide != null) b.addFormDataPart("guide", guide.joinToString(","))
        return json.decodeFromString(call("/api/items/preview", "POST", b.build()))
    }

    /** Returns the tagging job, which names the item. */
    suspend fun addItem(kind: String, p: Preview): String {
        val body = FormBody.Builder().add("kind", kind).add("orig", p.orig!!).add("cut", p.cut!!).add("white", p.white!!).build()
        return json.parseToJsonElement(call("/api/items", "POST", body)).jsonObject["job"]!!.jsonPrimitive.content
    }

    suspend fun editItem(id: Int, name: String? = null, slot: String? = null, worn: Boolean = false) {
        val body = buildJsonObject {
            if (name != null) put("name", name)
            if (slot != null) put("slot", slot)
            if (worn) put("worn", true)
        }
        call("/api/items/$id", "PATCH", body.body())
    }
    /** Names an item again. Returns the job. */
    suspend fun retag(id: Int): String =
        json.parseToJsonElement(call("/api/items/$id/retag", "POST", ByteArray(0).toRequestBody())).jsonObject["job"]!!.jsonPrimitive.content
    suspend fun deleteItem(id: Int) { call("/api/items/$id", "DELETE") }

    suspend fun suggest(occasion: String, weather: String): String {
        val body = buildJsonObject { put("occasion", occasion); put("weather", weather) }
        return json.parseToJsonElement(call("/api/suggest", "POST", body.body())).jsonObject["job"]!!.jsonPrimitive.content
    }

    /** Polls a job until it ends. The server carries on whatever the phone does, so a few lost polls (Wi-Fi asleep) are fine. */
    suspend fun wait(id: String, onTick: (Job) -> Unit = {}): Job {
        var lost = 0
        while (true) {
            val j = try { job(id) } catch (e: ApiException) { throw e } catch (e: IOException) {
                if (++lost > 10) throw e
                delay(3000)
                continue
            }
            lost = 0
            onTick(j)
            when (j.state) {
                "done" -> return j
                "error" -> throw ApiException(j.error ?: "That didn't work.")
            }
            delay(1000)
        }
    }

    companion object {
        /** First contact with a server: what it is and which certificate it shows. */
        suspend fun inspect(base: String): Pair<String, String> = withContext(Dispatchers.IO) {
            var cert: X509Certificate? = null
            val c = Pinning.inspecting(OkHttpClient.Builder(), { cert = it })
                .connectTimeout(8, TimeUnit.SECONDS).readTimeout(10, TimeUnit.SECONDS).build()
            c.newCall(Request.Builder().url("$base/api/info").build()).execute().use { r ->
                val name = runCatching { json.parseToJsonElement(r.body.string()).jsonObject["name"]?.jsonPrimitive?.content }.getOrNull()
                if (!r.isSuccessful || name != "FittingRoom") throw ApiException("That address answered, but it isn't a FittingRoom server.")
            }
            val fp = cert?.let { Pinning.fingerprint(it) } ?: throw ApiException("The server sent no certificate.")
            "FittingRoom" to fp
        }
    }
}
