package uk.jimtec.fittingroom.ui

import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import uk.jimtec.fittingroom.AppViewModel
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed

fun Modifier.clickableNoRipple(onClick: () -> Unit): Modifier = composed {
    clickable(remember { MutableInteractionSource() }, indication = null, onClick = onClick)
}

@Composable
fun plural(n: Int, one: String, many: String = one + "s") = if (n == 1) "$n $one" else "$n $many"

/** Shown instead of "nothing here" when the server hasn't answered. */
@Composable
fun Offline(vm: AppViewModel) {
    Text("Can't reach your server", style = MaterialTheme.typography.titleMedium)
    Text("Check that it's running and that this phone is on your home network.", color = MaterialTheme.colorScheme.onSurfaceVariant)
    Button({ vm.refresh() }) { Text("Try again") }
}
