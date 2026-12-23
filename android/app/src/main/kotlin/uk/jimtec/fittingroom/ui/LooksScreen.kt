package uk.jimtec.fittingroom.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import uk.jimtec.fittingroom.AppViewModel
import uk.jimtec.fittingroom.data.Look

@Composable
fun LooksScreen(vm: AppViewModel, modifier: Modifier, openDress: () -> Unit) {
    var saved by rememberSaveable { mutableStateOf(true) }
    var looks by remember { mutableStateOf<List<Look>?>(null) }
    var viewing by remember { mutableStateOf<Look?>(null) }
    var reload by remember { mutableIntStateOf(0) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(saved, reload) { looks = vm.looks(saved) }

    Box(modifier.fillMaxSize()) {
        LazyVerticalGrid(GridCells.Adaptive(150.dp), contentPadding = PaddingValues(16.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item(span = { GridItemSpan(maxLineSpan) }) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Looks", Modifier.weight(1f), style = MaterialTheme.typography.headlineMedium)
                    SingleChoiceSegmentedButtonRow {
                        listOf(true to "Saved", false to "Recent").forEachIndexed { i, (v, n) ->
                            SegmentedButton(saved == v, { saved = v }, SegmentedButtonDefaults.itemShape(i, 2)) { Text(n) }
                        }
                    }
                }
            }
            val l = looks
            if (l != null && l.isEmpty()) item(span = { GridItemSpan(maxLineSpan) }) {
                Column(Modifier.padding(vertical = 32.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(if (saved) "No saved looks yet" else "Nothing tried on yet", style = MaterialTheme.typography.titleMedium)
                    Text("Try something on in Dress, then save the looks you like.", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    OutlinedButton(openDress) { Text("Go to Dress") }
                }
            }
            items(l ?: emptyList(), key = { it.id }) { look ->
                ServerImage(look.file, Modifier.fillMaxWidth().aspectRatio(0.75f).clip(RoundedCornerShape(12.dp))
                    .background(MaterialTheme.colorScheme.surfaceContainer).clickableNoRipple { viewing = look },
                    ContentScale.Crop, "A look")
            }
        }
    }

    viewing?.let { look ->
        BackHandler { viewing = null }
        var confirmDelete by remember(look.id) { mutableStateOf(false) }
        Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
            ServerImage(look.file, Modifier.weight(1f).fillMaxWidth(), ContentScale.Fit, "A look")
            Row(Modifier.fillMaxWidth().padding(16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedButton({
                    if (confirmDelete) scope.launch { vm.deleteLook(look.id); viewing = null; reload++ } else confirmDelete = true
                }, Modifier.height(52.dp)) { Text(if (confirmDelete) "Sure?" else "Delete") }
                OutlinedButton({ scope.launch { vm.woreLook(look) } }, Modifier.weight(1f).height(52.dp)) { Text("I wore this") }
                Button({ viewing = null }, Modifier.height(52.dp)) { Text("Close") }
            }
        }
    }
}
