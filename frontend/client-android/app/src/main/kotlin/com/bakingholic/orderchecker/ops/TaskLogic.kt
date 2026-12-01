package com.bakingholic.orderchecker.ops

import com.bakingholic.orderchecker.R
import com.bakingholic.orderchecker.core.UiText

import com.bakingholic.orderchecker.api.model.ShopeeOrderResponse
import com.bakingholic.orderchecker.api.model.TaskLineResponse
import com.bakingholic.orderchecker.api.model.TaskResponse

/**
 * The worker's Tasks list (T9.4, V2_UX §2.9): tasks from the admin plus claimed orders that are
 * not *Picked* yet. Order-tasks are derived here with the Picking rule ([progress]), never stored
 * (V2_TASKS_DELTA R1.3), so they follow the order and pick frames the app already has.
 */
sealed interface TaskEntry {
    val blocked: Boolean

    data class Manual(val task: TaskResponse) : TaskEntry {
        override val blocked get() = task.status == TaskResponse.Status.BLOCKED
    }

    data class Order(val order: ShopeeOrderResponse, val progress: OrderProgress) : TaskEntry {
        override val blocked get() = false
    }
}

/**
 * Manual tasks first, oldest first (T11), then the claimed orders by ship-by (the most urgent
 * first). Done and cancelled tasks are not sent to workers; a *Picked* order leaves the list.
 */
fun taskEntries(tasks: List<TaskResponse>, orders: List<ShopeeOrderResponse>, picks: List<OrderPick>): List<TaskEntry> {
    val manual = tasks
        .filter { it.status == TaskResponse.Status.OPEN || it.status == TaskResponse.Status.BLOCKED }
        .sortedWith(compareBy({ it.createdAt }, { it.id }))
        .map { TaskEntry.Manual(it) }
    val claimed = orders
        .map { TaskEntry.Order(it, progress(it, picks)) }
        .filter { it.progress.state != OrderState.DONE }
        .sortedBy { it.order.shipBy }
    return manual + claimed
}

/** The number on the Home button: what can be worked on now (blocked tasks wait for the admin). */
fun openTaskCount(entries: List<TaskEntry>): Int = entries.count { !it.blocked }

fun TaskResponse.leaves(): List<TaskLineResponse> = lines.filter { it.kind == TaskLineResponse.Kind.LEAF }

fun TaskResponse.countLine(): TaskLineResponse? = lines.firstOrNull { it.kind == TaskLineResponse.Kind.COUNT }

/** SKUs picked exactly, of the task's lines ("2/5 done", as for orders). */
fun TaskResponse.pickedExactly(): Int = leaves().count { (it.picked ?: 0) == (it.qty ?: 0) }

/** A pick task line in the Picking colours. */
fun lineState(line: TaskLineResponse): LineState {
    val picked = line.picked ?: 0
    val required = line.qty ?: 0
    return when {
        picked == 0 -> LineState.NONE
        picked < required -> LineState.PARTIAL
        picked == required -> LineState.DONE
        else -> LineState.OVER
    }
}

/** One line saying what a task is, for the list. */
fun describeTask(task: TaskResponse): UiText = when (task.type) {
    TaskResponse.Type.COUNT -> {
        val line = task.countLine()
        val where = line?.location ?: task.currentLocation
        val what = line?.itemName ?: line?.sku
        UiText.join(
            what?.let { UiText.res(R.string.task_count_of, it) } ?: UiText.res(R.string.stock_count),
            where?.let { UiText.res(R.string.task_at, it) },
            separator = " · ",
        )
    }
    TaskResponse.Type.PICK -> UiText.join(
        pickTitle(task),
        UiText.res(R.string.done_of, task.pickedExactly(), task.leaves().size),
        separator = " · ",
    )
}

/** "Pick · Toko Sinar": a pick task's name without its progress. */
fun pickTitle(task: TaskResponse): UiText =
    UiText.join(UiText.res(R.string.task_pick), task.reference?.let { UiText.Raw(it) }, separator = " · ")

/** The over-quantity warning after a task pick (same rule and words as for an order, Q63). */
fun taskPickWarning(task: TaskResponse, resolvedSku: String, total: Int): UiText? {
    val required = task.leaves().firstOrNull { it.sku == resolvedSku }?.qty ?: return null
    return overWarning(resolvedSku, total, required)
}

/**
 * Quick reasons for *Can't finish* (UX-T7); the worker may also type one. The admin receives the
 * text in the worker's language.
 */
val CANT_FINISH_REASONS = listOf(R.string.reason_no_stock, R.string.reason_not_found, R.string.reason_damaged)
