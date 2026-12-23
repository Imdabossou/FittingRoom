package uk.jimtec.fittingroom.data

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.ImageDecoder
import android.net.Uri
import java.io.ByteArrayOutputStream
import kotlin.math.max
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * A gallery picture as an upright JPEG no bigger than the server uses. Phones also store HEIC and AVIF,
 * which the server can't read, and photos of up to 200 megapixels. Null if it can't be opened.
 */
suspend fun readPicture(context: Context, uri: Uri, maxSide: Int = 3000): ByteArray? = withContext(Dispatchers.IO) {
    runCatching {
        val bitmap = ImageDecoder.decodeBitmap(ImageDecoder.createSource(context.contentResolver, uri)) { decoder, info, _ ->
            decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
            val (w, h) = info.size.width to info.size.height
            val long = max(w, h)
            if (long > maxSide) decoder.setTargetSize(max(1, w * maxSide / long), max(1, h * maxSide / long))
        }
        // JPEG has no transparency: a shop's cut-out picture goes on white, not black
        val flat = if (!bitmap.hasAlpha()) bitmap else Bitmap.createBitmap(bitmap.width, bitmap.height, Bitmap.Config.ARGB_8888).also {
            Canvas(it).apply { drawColor(Color.WHITE); drawBitmap(bitmap, 0f, 0f, null) }
        }
        ByteArrayOutputStream().also { flat.compress(Bitmap.CompressFormat.JPEG, 92, it) }.toByteArray()
    }.getOrNull()
}
