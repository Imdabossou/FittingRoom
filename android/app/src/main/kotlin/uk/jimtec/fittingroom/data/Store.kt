package uk.jimtec.fittingroom.data

import android.content.Context
import androidx.core.content.edit

/** Small settings kept on the phone. Photos and clothes live on the server, never here. */
class Store(context: Context) {
    private val p = context.getSharedPreferences("fittingroom", Context.MODE_PRIVATE)

    var server: String?
        get() = p.getString("server", null)
        set(v) = p.edit { putString("server", v) }
    var fingerprint: String?
        get() = p.getString("fingerprint", null)
        set(v) = p.edit { putString("fingerprint", v) }
    var token: String?
        get() = p.getString("token", null)
        set(v) = p.edit { putString("token", v) }

    /** "system", "light" or "dark". */
    var theme: String
        get() = p.getString("theme", "system") ?: "system"
        set(v) = p.edit { putString("theme", v) }

    var photo: Int
        get() = p.getInt("photo", 0)
        set(v) = p.edit { putInt("photo", v) }

    /** Chosen item per rail, as slot=id pairs. */
    var pick: Map<String, Int>
        get() = (p.getString("pick", "") ?: "").split(",").mapNotNull {
            val kv = it.split("=")
            if (kv.size == 2) kv[1].toIntOrNull()?.let { id -> kv[0] to id } else null
        }.toMap()
        set(v) = p.edit { putString("pick", v.entries.joinToString(",") { "${it.key}=${it.value}" }) }

    fun forgetServer() {
        p.edit { remove("server"); remove("fingerprint"); remove("token"); remove("photo"); remove("pick") }
    }
}
