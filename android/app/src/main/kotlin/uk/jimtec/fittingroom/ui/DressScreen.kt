package uk.jimtec.fittingroom.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import kotlin.random.Random
import uk.jimtec.fittingroom.AppViewModel
import uk.jimtec.fittingroom.data.Item
import uk.jimtec.fittingroom.data.Slots

@Composable
fun DressScreen(vm: AppViewModel, modifier: Modifier, openCloset: () -> Unit, addPhoto: () -> Unit) {
    var suggesting by remember { mutableStateOf(false) }
    val photo = vm.currentPhoto()
    val tryable = vm.items.filter { it.tryable }

    Column(modifier.fillMaxSize()) {
        // ---- the mirror: read-only view at the top -----------------------------------------------
        Box(Modifier.weight(1f).fillMaxWidth().background(MaterialTheme.colorScheme.surfaceContainer)) {
            if (photo == null) {
                Column(Modifier.align(Alignment.Center).padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    if (!vm.loaded) CircularProgressIndicator()
                    else if (vm.offline) Offline(vm)
                    else {
                        Text("Add a photo of yourself", style = MaterialTheme.typography.titleLarge)
                        Text("Full length, facing the camera, in fitted clothes. It stays on your server.",
                            textAlign = TextAlign.Center, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        Button(addPhoto) { Text("Add a photo") }
                    }
                }
            } else {
                val shown = vm.look?.takeIf { !vm.showOriginal }?.file ?: photo.file
                ServerImage(shown, Modifier.fillMaxSize(), ContentScale.Fit,
                    if (shown == photo.file) "Your photo" else "You, wearing the chosen clothes")
                if (vm.photos.size > 1) {
                    Column(Modifier.padding(8.dp).align(Alignment.TopStart), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        vm.photos.take(5).forEach { p ->
                            val sel = p.id == vm.photoId
                            ServerImage(p.file, Modifier.size(40.dp, 52.dp).clip(RoundedCornerShape(6.dp))
                                .border(if (sel) 2.dp else 0.dp, if (sel) MaterialTheme.colorScheme.primary else Color.Transparent, RoundedCornerShape(6.dp))
                                .semantics { contentDescription = "Use this photo"; selected = sel }
                                .clickableNoRipple { vm.choosePhoto(p.id) }, ContentScale.Crop)
                        }
                    }
                }
                vm.why?.takeIf { vm.busy == null }?.let {
                    Surface(Modifier.align(Alignment.BottomCenter).padding(12.dp), shape = RoundedCornerShape(12.dp),
                        color = MaterialTheme.colorScheme.surfaceContainerHigh.copy(alpha = 0.92f)) {
                        Text(it, Modifier.padding(12.dp), style = MaterialTheme.typography.bodyMedium)
                    }
                }
                vm.busy?.let { b ->
                    Surface(Modifier.align(Alignment.BottomCenter).fillMaxWidth(),
                        color = MaterialTheme.colorScheme.surfaceContainerHigh.copy(alpha = 0.92f)) {
                        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text(b.stage, style = MaterialTheme.typography.bodyMedium)
                            LinearProgressIndicator({ b.progress }, Modifier.fillMaxWidth())
                        }
                    }
                }
            }
        }

        // ---- rails ------------------------------------------------------------------------------
        if (tryable.isEmpty()) {
            if (vm.loaded && !vm.offline) Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Your rails are empty. Add clothes in Closet.", color = MaterialTheme.colorScheme.onSurfaceVariant)
                OutlinedButton(openCloset) { Text("Go to Closet") }
            }
        } else {
            Slots.rails.forEach { (slot, name) ->
                val list = tryable.filter { it.slot == slot }
                if (list.isNotEmpty()) Rail(name, slot, list, vm.pick[slot]) { vm.choose(slot, it) }
            }
        }

        // ---- actions within thumb reach: these keep their places -----------------------------------
        val look = vm.look
        Row(Modifier.fillMaxWidth().padding(16.dp, 8.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            OutlinedButton({ suggesting = true }, Modifier.height(48.dp), enabled = vm.busy == null && tryable.size >= 2) { Text("Suggest") }
            // always present (disabled with nothing rendered) so the main button never changes size
            FilledTonalButton({ vm.toggleSaved() }, Modifier.height(48.dp), enabled = look != null,
                contentPadding = PaddingValues(horizontal = 14.dp)) { Text(if (look?.saved == 1) "Saved" else "Save") }
            FilledTonalButton({ vm.showOriginal = !vm.showOriginal }, Modifier.height(48.dp), enabled = look != null,
                contentPadding = PaddingValues(horizontal = 14.dp)) { Text(if (vm.showOriginal) "Outfit" else "Before") }
            Button(
                { if (look != null) vm.tryOn(Random.nextInt(1, 1_000_000)) else vm.tryOn() },
                Modifier.weight(1f).height(48.dp),
                enabled = vm.busy == null && photo != null && vm.picked().isNotEmpty(),
                contentPadding = PaddingValues(horizontal = 12.dp),
            ) { Text(if (look != null) "New version" else "Try it on", maxLines = 1) }
        }
    }
    if (suggesting) SuggestSheet(vm) { suggesting = false }
}

/** Clothes hanging from a rail: a line across, a hook above each item. */
@Composable
private fun Rail(name: String, slot: String, list: List<Item>, chosen: Int?, choose: (Int?) -> Unit) {
    val line = MaterialTheme.colorScheme.onSurface
    val hook = MaterialTheme.colorScheme.outline
    Box(Modifier.fillMaxWidth().padding(top = 2.dp)) {
        Canvas(Modifier.fillMaxWidth().height(14.dp)) {
            drawLine(line, Offset(0f, 12.dp.toPx()), Offset(size.width, 12.dp.toPx()), 1.5.dp.toPx())
        }
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier.semantics { contentDescription = name }) {
            item { Hanger(chosen == null, hook, "No ${name.lowercase()}", { choose(null) }) {
                Box(Modifier.size(64.dp, 68.dp).border(BorderStroke(1.5.dp, MaterialTheme.colorScheme.outlineVariant), RoundedCornerShape(8.dp)),
                    contentAlignment = Alignment.Center) { Text("None", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant) }
            } }
            items(list, key = { it.id }) { item ->
                Hanger(chosen == item.id, hook, item.name, { choose(item.id) }) {
                    ServerImage(item.file_cut, Modifier.size(64.dp, 68.dp).clip(RoundedCornerShape(8.dp)).background(Color.White))
                }
            }
        }
        Text(name, Modifier.align(Alignment.TopEnd).padding(end = 16.dp).background(MaterialTheme.colorScheme.background).padding(start = 6.dp),
            style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun Hanger(selected: Boolean, hook: Color, label: String, onClick: () -> Unit, content: @Composable () -> Unit) {
    val ring = if (selected) MaterialTheme.colorScheme.primary else Color.Transparent
    val hookColour = if (selected) MaterialTheme.colorScheme.primary else hook
    Column(Modifier.width(64.dp).semantics { contentDescription = label; this.selected = selected }.clickableNoRipple(onClick),
        horizontalAlignment = Alignment.CenterHorizontally) {
        Canvas(Modifier.size(12.dp, 16.dp)) {
            drawArc(hookColour, 180f, 180f, false, Offset(1.dp.toPx(), 4.dp.toPx()),
                androidx.compose.ui.geometry.Size(10.dp.toPx(), 12.dp.toPx()), style = Stroke(1.5.dp.toPx()))
            drawLine(hookColour, Offset(1.dp.toPx(), 10.dp.toPx()), Offset(1.dp.toPx(), 16.dp.toPx()), 1.5.dp.toPx())
            drawLine(hookColour, Offset(11.dp.toPx(), 10.dp.toPx()), Offset(11.dp.toPx(), 16.dp.toPx()), 1.5.dp.toPx())
        }
        Box(Modifier.border(2.dp, ring, RoundedCornerShape(10.dp)).padding(2.dp)) { content() }
    }
}
