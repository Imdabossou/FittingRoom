package uk.jimtec.fittingroom.data

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement

@Serializable
data class Item(
    val id: Int,
    val name: String = "",
    val slot: String = "accessory",
    val type: String? = null,
    val colours: List<String> = emptyList(),
    val pattern: String? = null,
    val formality: String? = null,
    val warmth: String? = null,
    val seasons: List<String> = emptyList(),
    val file_cut: String = "",
    val file_white: String = "",
    /** 0: waiting to be named, 1: named, 2: naming failed. */
    val tagged: Int = 0,
    val worn: Int = 0,
    val tryable: Boolean = false,
)

@Serializable
data class Photo(val id: Int, val file: String, val tips: String? = null)

@Serializable
data class Look(
    val id: Int,
    val photo_id: Int = 0,
    val items: String = "[]",
    val file: String = "",
    val saved: Int = 0,
    val seed: Int? = null,
)

@Serializable
data class Job(
    val id: String,
    val state: String,
    val progress: Double = 0.0,
    val stage: String? = null,
    val ahead: Int? = null,
    val error: String? = null,
    val result: JsonElement? = null,
)

@Serializable
data class Preview(
    val ok: Boolean = false,
    val problem: String? = null,
    val orig: String? = null,
    val cut: String? = null,
    val white: String? = null,
)

@Serializable
data class Outfit(val items: List<Int>, val why: String = "")

@Serializable
data class PersonCheck(val ok: Boolean = true, val tips: List<String> = emptyList())

/** Where a garment goes on the Dress screen's rails. */
object Slots {
    val rails = listOf("upper" to "Tops", "lower" to "Bottoms", "dress" to "Dresses", "outer" to "Layers")
    val all = listOf(
        "upper" to "Top", "outer" to "Layer (jacket, coat)", "lower" to "Bottoms",
        "dress" to "Dress or jumpsuit", "shoes" to "Shoes", "accessory" to "Other",
    )
}
