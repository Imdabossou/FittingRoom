package uk.jimtec.fittingroom.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import uk.jimtec.fittingroom.AppViewModel
import uk.jimtec.fittingroom.data.Item
import uk.jimtec.fittingroom.data.Preview
import uk.jimtec.fittingroom.data.Slots

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ClosetScreen(vm: AppViewModel, modifier: Modifier, capture: (String, String) -> Unit,
                 captured: Captured?, clearCaptured: () -> Unit) {
    var filter by rememberSaveable { mutableStateOf("all") }
    var adding by remember { mutableStateOf(false) }
    var editing by remember { mutableStateOf<Item?>(null) }
    val filters = listOf("all" to "All", "upper" to "Tops", "lower" to "Bottoms", "dress" to "Dresses",
        "outer" to "Layers", "shoes" to "Shoes", "accessory" to "Other")
    val list = vm.items.filter { filter == "all" || it.slot == filter }

    Box(modifier.fillMaxSize()) {
        LazyVerticalGrid(GridCells.Adaptive(104.dp), contentPadding = PaddingValues(16.dp, 16.dp, 16.dp, 96.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item(span = { GridItemSpan(maxLineSpan) }) {
                Row(verticalAlignment = Alignment.Bottom) {
                    Text("Closet", Modifier.weight(1f), style = MaterialTheme.typography.headlineMedium)
                    Text(plural(vm.items.size, "item"), color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            item(span = { GridItemSpan(maxLineSpan) }) {
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(filters) { (k, n) -> FilterChip(filter == k, { filter = k }, { Text(n) }) }
                }
            }
            if (list.isEmpty() && vm.loaded) item(span = { GridItemSpan(maxLineSpan) }) {
                Column(Modifier.padding(vertical = 32.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (vm.offline && vm.items.isEmpty()) Offline(vm)
                    else Text(if (vm.items.isEmpty()) "Your closet is empty" else "Nothing here yet", style = MaterialTheme.typography.titleMedium)
                    if (!vm.offline) Text("Lay an item flat on a plain sheet or floor and take a photo from above. The server cuts it out and names it.",
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            items(list, key = { it.id }) { item ->
                Column(Modifier.clickableNoRipple { editing = item }, verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Box(Modifier.fillMaxWidth().aspectRatio(0.75f).clip(RoundedCornerShape(12.dp)).background(Color.White)
                        .border(1.dp, MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(12.dp))) {
                        ServerImage(item.file_cut, Modifier.fillMaxSize().padding(6.dp), description = item.name)
                        if (item.tagged != 1) Surface(Modifier.align(Alignment.BottomStart).padding(6.dp), shape = RoundedCornerShape(50),
                            color = MaterialTheme.colorScheme.surfaceContainerHigh) {
                            Text(if (item.tagged == 0) "Naming…" else "Not named", Modifier.padding(8.dp, 2.dp), style = MaterialTheme.typography.labelSmall)
                        }
                    }
                    Text(item.name, style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    if (item.colours.isNotEmpty()) Text(item.colours.joinToString(", "), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }
        }
        ExtendedFloatingActionButton({ adding = true }, Modifier.align(Alignment.BottomEnd).padding(16.dp)) { Text("Add clothes") }
    }

    if (adding) ModalBottomSheet({ adding = false }) {
        Column(Modifier.padding(horizontal = 16.dp).navigationBarsPadding().padding(bottom = 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("What are you adding?", style = MaterialTheme.typography.titleMedium)
            Text("Lay it flat on a plain sheet or floor that contrasts with it: dark things on a light sheet, light things on a dark one. Smooth it out with the sleeves to the sides.",
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            KINDS.chunked(4).forEach { row ->
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    row.forEach { (k, n) ->
                        OutlinedCard({ adding = false; capture(k, n) }, Modifier.weight(1f)) {
                            Column(Modifier.fillMaxWidth().padding(vertical = 10.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                                KindIcon(k, MaterialTheme.colorScheme.onSurface)
                                Text(n, style = MaterialTheme.typography.labelMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                        }
                    }
                }
            }
        }
    }

    editing?.let { item -> ItemSheet(vm, item) { editing = null } }
    captured?.let { c -> CutoutSheet(vm, c, retake = { clearCaptured(); capture(c.kind, c.label) }, close = clearCaptured) }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ItemSheet(vm: AppViewModel, item: Item, close: () -> Unit) {
    var name by remember { mutableStateOf(item.name) }
    var slot by remember { mutableStateOf(item.slot) }
    var confirmDelete by remember { mutableStateOf(false) }
    ModalBottomSheet(close, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.padding(horizontal = 16.dp).navigationBarsPadding().padding(bottom = 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(Modifier.fillMaxWidth().height(220.dp).clip(RoundedCornerShape(12.dp)).background(Color.White)) {
                ServerImage(item.file_cut, Modifier.fillMaxSize().padding(8.dp))
            }
            val details = listOfNotNull(
                listOfNotNull(item.type, item.colours.joinToString(", ").ifBlank { null }?.let { "in $it" }).joinToString(" ").ifBlank { null },
                listOfNotNull(item.pattern, item.formality, item.warmth?.let { "$it warmth" }).joinToString(", ").ifBlank { null },
                item.seasons.joinToString(", ").ifBlank { null }?.let { "Good for $it" },
                "Worn ${plural(item.worn, "time")}",
            ).map { it.replaceFirstChar(Char::uppercase) }
            Text(details.joinToString(". ") + ".", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (item.tagged == 2) Row(verticalAlignment = Alignment.CenterVertically) {
                Text("The server couldn't name this one.", Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                OutlinedButton({ vm.nameAgain(item.id); close() }) { Text("Try again") }
            }
            OutlinedTextField(name, { name = it.take(40) }, Modifier.fillMaxWidth(), label = { Text("Name") }, singleLine = true)
            Text("Goes on the rail for", style = MaterialTheme.typography.labelLarge)
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(Slots.all) { (k, n) -> FilterChip(slot == k, { slot = k }, { Text(n) }) }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                OutlinedButton({ if (confirmDelete) { vm.deleteItem(item.id); close() } else confirmDelete = true },
                    Modifier.weight(1f).height(52.dp)) { Text(if (confirmDelete) "Tap again to delete" else "Delete", maxLines = 1) }
                Button({ vm.editItem(item.id, name.trim().takeIf { it.isNotEmpty() && it != item.name }, slot); close() }, Modifier.weight(1f).height(52.dp)) { Text("Save") }
            }
        }
    }
}

/** Shows the cut-out item from a fresh photo and asks whether to keep it. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun CutoutSheet(vm: AppViewModel, c: Captured, retake: () -> Unit, close: () -> Unit) {
    var preview by remember(c) { mutableStateOf<Preview?>(null) }
    var failed by remember(c) { mutableStateOf<String?>(null) }
    LaunchedEffect(c) {
        val p = vm.preview(c.shot.bytes, c.shot.guide) { failed = it }
        if (p == null) { if (failed == null) failed = "Couldn't cut it out." }
        else if (p.cut == null) failed = p.problem ?: "Couldn't find the item in that photo."
        else preview = p
    }
    ModalBottomSheet(close, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.padding(horizontal = 16.dp).navigationBarsPadding().padding(bottom = 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(c.label, style = MaterialTheme.typography.titleMedium)
            Box(Modifier.fillMaxWidth().height(300.dp).clip(RoundedCornerShape(12.dp)).background(Color.White), contentAlignment = Alignment.Center) {
                val p = preview
                when {
                    p?.cut != null -> ServerImage(p.cut, Modifier.fillMaxSize().padding(8.dp), description = "The cut-out item")
                    failed == null -> CircularProgressIndicator()
                }
            }
            val p = preview
            Text(
                failed ?: p?.problem ?: if (p != null) "Check the edges. If bits of background came along, or bits of the item are missing, take it again." else "Cutting it out…",
                color = if (failed != null || p?.problem != null) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant,
                style = MaterialTheme.typography.bodyMedium,
            )
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                OutlinedButton(retake, Modifier.weight(1f).height(52.dp)) { Text("Take it again") }
                Button({ vm.addItem(c.kind, p!!); close() }, Modifier.weight(1f).height(52.dp), enabled = p?.cut != null) { Text("Add to closet") }
            }
        }
    }
}
